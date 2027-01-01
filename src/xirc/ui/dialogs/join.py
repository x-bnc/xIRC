"""Join a channel: type its name or pick one of yours, with an optional key and "join it every time"."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMessageBox, QPushButton, QVBoxLayout)

from ...core.events import BufferKind, ConnState
from ...core.session import SERVER
from ...i18n import _
from ...protocol.isupport import casefold


def channel_name(text: str) -> str:
    """'xirc' -> '#xirc'; names that already start with a channel prefix stay as they are."""
    text = text.strip().split()[0] if text.strip() else ""
    return text if not text or text[0] in "#&!+" else "#" + text


class JoinChannelDialog(QDialog):
    def __init__(self, window, nid: str):
        super().__init__(window)
        self.win = window
        self.setWindowTitle(_("Entrar en un canal"))
        self.setMinimumWidth(460)
        self.network = QComboBox()
        for n in window.manager.config.networks:
            if window.net_state.get(n.id, {}).get("state") == ConnState.CONNECTED:
                self.network.addItem(window.manager.network_name(n.id), n.id)
        self.network.setCurrentIndex(max(0, self.network.findData(nid)))
        self.network.currentIndexChanged.connect(self._fill)
        self.channel = QLineEdit()
        self.channel.setPlaceholderText(_("#canal"))
        self.channel.setAccessibleName(_("Nombre del canal"))
        self.has_key = QCheckBox(_("El canal tiene contraseña"))
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.Password)
        self.key.setPlaceholderText(_("contraseña del canal"))
        self.key.setAccessibleName(_("Contraseña del canal"))
        self.key.setVisible(False)
        self.has_key.toggled.connect(self.key.setVisible)
        self.always = QCheckBox(_("Entrar automáticamente cada vez que me conecte"))
        self.mine = QListWidget()
        self.mine.setAccessibleName(_("Tus canales"))
        self.mine.setMaximumHeight(150)
        self.mine.itemClicked.connect(lambda it: self.channel.setText(it.data(Qt.UserRole)))
        self.mine.itemDoubleClicked.connect(lambda it: (self.channel.setText(it.data(Qt.UserRole)), self._join()))
        self.mine_label = QLabel(_("Tus canales en esta red (pulsa uno para elegirlo):"))
        self.mine_label.setObjectName("muted")
        form = QFormLayout()
        if self.network.count() > 1:
            form.addRow(_("Red:"), self.network)
        form.addRow(_("Canal:"), self.channel)
        form.addRow("", self.has_key)
        form.addRow("", self.key)
        form.addRow("", self.always)
        browse = QPushButton(_("Buscar en la lista de canales…"))
        browse.clicked.connect(self._browse)
        cancel = QPushButton(_("Cancelar"))
        cancel.clicked.connect(self.reject)
        self.go = QPushButton(_("Entrar"))
        self.go.setDefault(True)
        self.go.clicked.connect(self._join)
        row = QHBoxLayout()
        row.addWidget(browse)
        row.addStretch(1)
        row.addWidget(cancel)
        row.addWidget(self.go)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(self.mine_label)
        lay.addWidget(self.mine)
        lay.addLayout(row)
        self._fill()
        self.channel.setFocus()

    @property
    def nid(self) -> str:
        return self.network.currentData() or ""

    def _fill(self) -> None:
        """Favorites, channels joined automatically and channels open in xIRC, without repeats."""
        self.mine.clear()
        net = self.win.manager.config.network(self.nid)
        seen: dict[str, str] = {}
        if net is not None:
            for key, cp in net.channel_prefs.items():
                if cp.favorite:
                    seen.setdefault(key, key)
            for entry in net.autojoin:
                if entry.split():
                    seen.setdefault(casefold(entry.split()[0]), entry.split()[0])
        for (nid, key), buf in self.win.buffers.items():
            if nid == self.nid and buf.kind == BufferKind.CHANNEL:
                seen[key] = buf.name
        for key, name in sorted(seen.items()):
            buf = self.win.buffers.get((self.nid, key))
            joined = buf is not None and buf.joined
            item = QListWidgetItem(name + (_("  · ya estás dentro") if joined else ""))
            item.setData(Qt.UserRole, name)
            self.mine.addItem(item)
        self.mine.setVisible(bool(seen))
        self.mine_label.setVisible(bool(seen))

    def _browse(self) -> None:
        self.win._open_channel_list(self.nid, request=True)
        self.accept()

    def _join(self) -> None:
        chan = channel_name(self.channel.text())
        if not chan or len(chan) < 2 or any(ch in chan for ch in " ,\x07"):
            QMessageBox.warning(self, _("xIRC"), _("Escribe el nombre del canal, por ejemplo #xirc"))
            return
        key = self.key.text().strip() if self.has_key.isChecked() else ""
        if self.has_key.isChecked() and (not key or " " in key):
            QMessageBox.warning(self, _("xIRC"), _("Escribe la contraseña del canal (sin espacios)"))
            return
        nid = self.nid
        if self.always.isChecked():
            net = self.win.manager.config.network(nid)
            if net is not None:
                net.autojoin = [x for x in net.autojoin if not x.split() or casefold(x.split()[0]) != casefold(chan)]
                net.autojoin.append(f"{chan} {key}".strip())
                self.win.manager.save_config()
        buf = self.win.buffers.get((nid, casefold(chan)))
        if buf is not None and buf.joined:
            self.win.select_buffer(nid, casefold(chan))
        else:
            self.win.manager.execute(nid, SERVER, f"/join {chan} {key}".strip())
        self.accept()
