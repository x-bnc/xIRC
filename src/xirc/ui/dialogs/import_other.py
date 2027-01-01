"""Import networks (servers, nicks, channels, commands, passwords) and aliases from HexChat or mIRC."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout)

from ...core import importers
from ...i18n import _
from ..fit import WrapLabel, fit_window


class ImportOtherDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.win = window
        self.result_data: importers.ImportResult | None = None
        self.added: list = []
        self.setWindowTitle(_("Importar de otro cliente IRC"))
        self.setMinimumSize(600, 420)
        self.source = QComboBox()
        self.source.addItem("HexChat", "hexchat")
        self.source.addItem("mIRC", "mirc")
        self.folder = QLineEdit()
        browse = QPushButton(_("Elegir…"))
        browse.clicked.connect(self._browse)
        row = QHBoxLayout()
        row.addWidget(self.folder, 1)
        row.addWidget(browse)
        form = QFormLayout()
        form.addRow(_("Programa:"), self.source)
        form.addRow(_("Carpeta de su configuración:"), row)
        self.list = QListWidget()
        self.list.setAccessibleName(_("Redes que se importarán"))
        self.info = WrapLabel()
        self.info.setObjectName("muted")
        self.bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.bb.button(QDialogButtonBox.Ok).setText(_("Importar"))
        self.bb.button(QDialogButtonBox.Cancel).setText(_("Cancelar"))
        self.bb.accepted.connect(self._apply)
        self.bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(QLabel(_("Marca las redes que quieres traer a xIRC:")))
        lay.addWidget(self.list, 1)
        lay.addWidget(self.info)
        lay.addWidget(self.bb)
        self.source.currentIndexChanged.connect(self._default_folder)
        self.folder.editingFinished.connect(self._read)
        # start with the program whose configuration is on this computer
        if not (importers.hexchat_dir() / "servlist.conf").exists() and (importers.mirc_dir() / "servers.ini").exists():
            self.source.setCurrentIndex(1)
        self._default_folder()

    def _default_folder(self) -> None:
        d = importers.hexchat_dir() if self.source.currentData() == "hexchat" else importers.mirc_dir()
        self.folder.setText(str(d))
        self._read()

    def _browse(self) -> None:
        d = QFileDialog.getExistingDirectory(self, _("Carpeta de la configuración"), self.folder.text())
        if d:
            self.folder.setText(d)
            self._read()

    def _read(self) -> None:
        folder = Path(self.folder.text().strip()).expanduser()
        read = importers.import_hexchat if self.source.currentData() == "hexchat" else importers.import_mirc
        try:
            self.result_data = read(folder)
        except OSError as exc:
            self.result_data = None
            self.list.clear()
            self.info.setText(_("No se pudo leer {path}: {x}").format(path=folder, x=exc))
            fit_window(self)
            self.bb.button(QDialogButtonBox.Ok).setEnabled(False)
            return
        have = {(n.name.lower(), n.servers[0].host.lower()) for n in self.win.manager.config.networks if n.servers}
        self.list.clear()
        for item in self.result_data.networks:
            n = item.network
            known = (n.name.lower(), n.servers[0].host.lower()) in have
            s = n.servers[0]
            label = f"{n.name} — {s.host}:{'+' if s.tls else ''}{s.port}"
            if n.autojoin:
                label += " · " + (_("{n} canal") if len(n.autojoin) == 1 else _("{n} canales")).format(n=len(n.autojoin))
            if known:
                label += " · " + _("ya está en xIRC")
            li = QListWidgetItem(label)
            li.setFlags((li.flags() | Qt.ItemIsUserCheckable) & ~(Qt.ItemIsEnabled if known else Qt.NoItemFlags))
            li.setCheckState(Qt.Unchecked if known else Qt.Checked)
            self.list.addItem(li)
        parts = []
        if self.result_data.aliases:
            parts.append((_("También se añaden {n} alias (los que ya tienes no se cambian).") if len(
                self.result_data.aliases) != 1 else _("También se añade 1 alias.")).format(n=len(self.result_data.aliases)))
        if self.result_data.skipped:
            parts.append(_("No se importa: {x}").format(x="; ".join(self.result_data.skipped)))
        if not self.result_data.networks:
            parts.insert(0, _("No hay redes de {program} en esa carpeta.").format(program=self.result_data.source))
        parts.append(_("Las contraseñas que encuentre se guardan en el almacén de contraseñas del sistema."))
        self.info.setText(" ".join(p if p.endswith((".", "!", "?", "…")) else p + "." for p in parts))
        fit_window(self)                 # a longer text: the window grows instead of cutting it
        self.bb.button(QDialogButtonBox.Ok).setEnabled(bool(self.result_data.networks or self.result_data.aliases))

    def _apply(self) -> None:
        if self.result_data is None:
            return
        chosen = [item for i, item in enumerate(self.result_data.networks)
                  if self.list.item(i).checkState() == Qt.Checked]
        subset = importers.ImportResult(self.result_data.source, chosen, self.result_data.aliases)
        mgr = self.win.manager
        self.added, _skipped = importers.apply_import(subset, mgr.config, mgr.secrets)
        mgr.save_config()
        self.accept()
