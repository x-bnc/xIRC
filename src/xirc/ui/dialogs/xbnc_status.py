"""The state of an xBNC account, read from its panel: networks, their state, nick, channels and connected
devices, without opening the browser. It uses a read-only API token of the panel (Your account → API tokens),
kept in the system's password store."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)

from ...core import xbnc
from ...i18n import _

TOKEN_KIND = "panel_token"


def token_owner(host: str, user: str) -> str:
    return xbnc.panel_token_owner(host, user)


def state_label(state: str) -> str:
    return {"connected": _("● Conectada"), "connecting": _("◌ Conectando"), "disconnected": _("○ Desconectada"),
            "disabled": _("– Desactivada")}.get(state, state)


def uptime_text(seconds: int) -> str:
    days, rest = divmod(max(0, seconds), 86400)
    hours, rest = divmod(rest, 3600)
    return (_("{d} d {h} h").format(d=days, h=hours) if days else
            _("{h} h {m} min").format(h=hours, m=rest // 60))


class XbncStatusDialog(QDialog):
    def __init__(self, window, root, parent=None):
        super().__init__(parent or window)
        self.win, self.root = window, root
        self.secrets = window.manager.secrets
        self.owner = token_owner(root.servers[0].host, root.bnc_user)
        self.setWindowTitle(_("Estado de la cuenta {user} en {host}").format(user=root.bnc_user,
                                                                            host=root.servers[0].host))
        self.setMinimumSize(640, 380)
        form = QFormLayout()
        self.url = QLineEdit(root.bnc_panel_url)
        self.url.setPlaceholderText("https://bnc.example.com:8443/")
        form.addRow(_("Panel:"), self.url)
        self.token = QLineEdit(self.secrets.get(self.owner, TOKEN_KIND) or "")
        self.token.setEchoMode(QLineEdit.Password)
        self.token.setPlaceholderText("xbnc_…")
        self.token.setToolTip(_("Un token de solo lectura del panel: Tu cuenta → Tokens de API → alcance «read». "
                                "Se guarda en el almacén de contraseñas del sistema."))
        form.addRow(_("Token de API:"), self.token)
        self.summary = QLabel()
        self.summary.setObjectName("muted")
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels([_("Red"), _("Estado"), _("Nick"), _("Canales"), _("Dispositivos"),
                                              _("Último error")])
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        h = self.table.horizontalHeader()
        for c in range(5):
            h.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(5, QHeaderView.Stretch)
        self.refresh = QPushButton(_("Actualizar"))
        self.refresh.clicked.connect(self.load)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.button(QDialogButtonBox.Close).setText(_("Cerrar"))
        bb.rejected.connect(self.reject)
        row = QHBoxLayout()
        row.addWidget(self.summary, 1)
        row.addWidget(self.refresh)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addLayout(row)
        lay.addWidget(self.table, 1)
        lay.addWidget(bb)
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="xirc-panel")
        self._timer = QTimer(self)
        self._timer.setInterval(100)
        self._timer.timeout.connect(self._check)
        self._future = None
        if self.token.text() and self.url.text():
            QTimer.singleShot(0, self.load)
        else:
            self.summary.setText(_("Crea un token de solo lectura en el panel (Tu cuenta → Tokens de API) y "
                                   "pégalo aquí."))
            self.summary.setWordWrap(True)

    def load(self) -> None:
        url, token = self.url.text().strip(), self.token.text().strip()
        if not url:
            self.summary.setText(_("Escribe la dirección del panel."))
            return
        if not url.startswith("https://"):
            url = "https://" + url.split("://", 1)[-1]
            self.url.setText(url)
        self.refresh.setEnabled(False)
        self.summary.setText(_("Leyendo el panel…"))
        host = (urlsplit(url).hostname or "").lower()
        pins = [v["fingerprint"] for k, v in self.win.manager.known_hosts.pins.items() if k.rsplit(":", 1)[0] == host]
        self._future = self._pool.submit(xbnc.panel_status, url, token, pinned=pins)
        self._timer.start()

    def _check(self) -> None:
        if self._future is None or not self._future.done():
            return
        self._timer.stop()
        self.refresh.setEnabled(True)
        try:
            st = self._future.result()
        except xbnc.PanelError as exc:
            self.summary.setText("⚠ " + str(exc))
            return
        # it worked: remember the address and the token
        self.root.bnc_panel_url = self.url.text().strip()
        self.secrets.set(self.owner, TOKEN_KIND, self.token.text().strip())
        self.win.manager.save_config()
        up = sum(1 for n in st.networks if n.state == "connected")
        self.summary.setText(_("xBNC {v} · en marcha desde hace {t} · {up} de {n} redes conectadas").format(
            v=st.version, t=uptime_text(st.uptime_seconds), up=up, n=len(st.networks)))
        self.table.setRowCount(len(st.networks))
        for r, n in enumerate(st.networks):
            for c, value in enumerate((n.name, state_label(n.state), n.nick, str(n.channels), str(n.clients),
                                       n.last_error)):
                item = QTableWidgetItem(value)
                if c in (3, 4):
                    item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if c == 5 and value:
                    item.setToolTip(value)
                self.table.setItem(r, c, item)

    def done(self, result: int) -> None:
        self._timer.stop()
        self._pool.shutdown(wait=False, cancel_futures=True)
        super().done(result)
