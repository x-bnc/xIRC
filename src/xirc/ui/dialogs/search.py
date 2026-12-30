"""History search across every network and conversation (SQLite FTS5)."""
from __future__ import annotations

from datetime import datetime, time, timezone
from pathlib import Path

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QDialog, QFileDialog, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QMessageBox, QPushButton, QTableWidget, QTableWidgetItem,
                               QVBoxLayout)

from ...protocol import formatting
from ...i18n import _


class SearchDialog(QDialog):
    def __init__(self, window, text: str = "", network: str | None = None, buffer: str | None = None):
        super().__init__(window)
        self.win = window
        self.store = window.manager.history
        self.setWindowTitle(_("Buscar en el historial — xIRC"))
        self.resize(940, 560)
        self.query = QLineEdit(text)
        self.query.setPlaceholderText(_('Palabras o "frase exacta" (sin distinguir mayúsculas ni acentos)'))
        self.query.returnPressed.connect(self.run)
        self.network = QComboBox()
        self.network.addItem(_("Todas las redes"), None)
        for n in window.manager.config.networks:
            self.network.addItem(n.name, n.id)
        self.buffer = QComboBox()
        self.network.currentIndexChanged.connect(self._fill_buffers)
        self.nick = QLineEdit()
        self.nick.setPlaceholderText(_("Nick (opcional)"))
        self.since = QDateEdit(QDate.currentDate().addYears(-1))
        self.until = QDateEdit(QDate.currentDate())
        for d in (self.since, self.until):
            d.setCalendarPopup(True)
            d.setDisplayFormat("dd/MM/yyyy")
        self.use_dates = QCheckBox(_("Entre fechas"))
        self.mentions = QCheckBox(_("Solo menciones"))
        go = QPushButton(_("Buscar"))
        go.setDefault(True)
        go.clicked.connect(self.run)
        export = QPushButton(_("Exportar conversación…"))
        export.clicked.connect(self._export)
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels([_("Fecha"), _("Red"), _("Conversación"), _("Nick"), _("Mensaje")])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
        self.table.doubleClicked.connect(self._open)
        self.status = QLabel("")
        self.status.setObjectName("muted")
        r1 = QHBoxLayout()
        r1.addWidget(self.query, 1)
        r1.addWidget(go)
        r2 = QHBoxLayout()
        for w in (self.network, self.buffer, self.nick, self.use_dates, self.since, QLabel("–"), self.until, self.mentions):
            r2.addWidget(w)
        r2.addStretch()
        r3 = QHBoxLayout()
        r3.addWidget(self.status, 1)
        r3.addWidget(export)
        lay = QVBoxLayout(self)
        lay.addLayout(r1)
        lay.addLayout(r2)
        lay.addWidget(self.table)
        lay.addLayout(r3)
        self._rows = []
        if network:
            i = self.network.findData(network)
            if i >= 0:
                self.network.setCurrentIndex(i)
        self._fill_buffers()
        if buffer:
            i = self.buffer.findData(buffer)
            if i >= 0:
                self.buffer.setCurrentIndex(i)
        if text:
            self.run()

    def _fill_buffers(self) -> None:
        nid = self.network.currentData()
        self.buffer.clear()
        self.buffer.addItem(_("Todas las conversaciones"), None)
        for net, _nn, buf, name in self.store.buffers():
            if nid is None or net == nid:
                self.buffer.addItem(name or _("(servidor)"), buf)

    def run(self) -> None:
        since = until = None
        if self.use_dates.isChecked():
            since = datetime.combine(self.since.date().toPython(), time.min).astimezone(timezone.utc)
            until = datetime.combine(self.until.date().toPython(), time.max).astimezone(timezone.utc)
        rows = self.store.search(self.query.text(), network=self.network.currentData(),
                                 buffer=self.buffer.currentData(), nick=self.nick.text().strip() or None,
                                 since=since, until=until, mentions_only=self.mentions.isChecked(), limit=500)
        self._rows = rows
        self.table.setRowCount(len(rows))
        for r, m in enumerate(rows):
            vals = (m.time.astimezone().strftime("%d/%m/%Y %H:%M"), m.network_name, m.buffer_name or _("(servidor)"),
                    m.nick, formatting.strip(m.text))
            for c, v in enumerate(vals):
                item = QTableWidgetItem(v)
                if c == 4:
                    item.setToolTip(v)
                self.table.setItem(r, c, item)
        self.status.setText(_("{n} resultados").format(n=len(rows)) + (_(" (máximo 500)") if len(rows) == 500 else "")
                            + _(' · {x} mensajes guardados').format(x=self.store.count()))

    def _open(self, index) -> None:
        m = self._rows[index.row()]
        if (m.network, m.buffer) in self.win.buffers:
            self.win.select_buffer(m.network, m.buffer)
            self.win.raise_()

    def _export(self) -> None:
        nid, buf = self.network.currentData(), self.buffer.currentData()
        if nid is None or buf is None:
            QMessageBox.information(self, _("xIRC"), _("Elige una red y una conversación para exportarla"))
            return
        path, filt = QFileDialog.getSaveFileName(self, _("Exportar conversación"), f"{buf.strip('#') or 'server'}.txt",
                                                 _("Texto (*.txt);;JSON (*.json)"))
        if path:
            fmt = "json" if path.endswith(".json") or "JSON" in filt else "txt"
            try:
                Path(path).write_text(self.store.export(nid, buf, fmt), encoding="utf-8")
            except OSError as exc:
                QMessageBox.warning(self, _("xIRC"), _('No se pudo exportar: {exc}').format(exc=exc))
