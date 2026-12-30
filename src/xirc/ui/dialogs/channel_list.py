"""Server channel list (LIST) with filtering and sorting."""
from __future__ import annotations

from PySide6.QtCore import QSortFilterProxyModel, Qt
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton, QSpinBox,
                               QTableView, QVBoxLayout)

from ...core.events import ChannelListBatch
from ...protocol import formatting
from ...i18n import _


class _Proxy(QSortFilterProxyModel):
    min_users = 0

    def filterAcceptsRow(self, row, parent) -> bool:
        m = self.sourceModel()
        users = m.item(row, 1).data(Qt.UserRole) or 0
        if users < self.min_users:
            return False
        text = self.filterRegularExpression().pattern().lower()
        if not text:
            return True
        return text in m.item(row, 0).text().lower() or text in m.item(row, 2).text().lower()


class ChannelListDialog(QDialog):
    def __init__(self, window, network_id: str):
        super().__init__(window)
        self.win = window
        self.network_id = network_id
        self.setWindowTitle(_('Lista de canales — {x}').format(x=window.manager.network_name(network_id)))
        self.resize(760, 520)
        self.model = QStandardItemModel(0, 3)
        self.model.setHorizontalHeaderLabels([_("Canal"), _("Usuarios"), _("Tema")])
        self.proxy = _Proxy()
        self.proxy.setSourceModel(self.model)
        self.proxy.setSortRole(Qt.UserRole)
        self.view = QTableView()
        self.view.setModel(self.proxy)
        self.view.setSortingEnabled(True)
        self.view.setSelectionBehavior(QTableView.SelectRows)
        self.view.setEditTriggers(QTableView.NoEditTriggers)
        self.view.verticalHeader().setVisible(False)
        self.view.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.view.doubleClicked.connect(self._join)
        self.search = QLineEdit()
        self.search.setPlaceholderText(_("Buscar por nombre o tema…"))
        self.search.textChanged.connect(self._filter)
        self.min_users = QSpinBox()
        self.min_users.setRange(0, 100000)
        self.min_users.setPrefix(_("mín. usuarios: "))
        self.min_users.valueChanged.connect(self._filter)
        self.status = QLabel(_("Solicitando lista al servidor…"))
        self.status.setObjectName("muted")
        refresh = QPushButton(_("Actualizar"))
        refresh.clicked.connect(self.refresh)
        join = QPushButton(_("Entrar"))
        join.setDefault(True)
        join.clicked.connect(lambda: self._join(self.view.currentIndex()))
        top = QHBoxLayout()
        top.addWidget(self.search, 1)
        top.addWidget(self.min_users)
        top.addWidget(refresh)
        bottom = QHBoxLayout()
        bottom.addWidget(self.status, 1)
        bottom.addWidget(join)
        lay = QVBoxLayout(self)
        lay.addLayout(top)
        lay.addWidget(self.view)
        lay.addLayout(bottom)

    def refresh(self) -> None:
        self.model.removeRows(0, self.model.rowCount())
        self.status.setText(_("Solicitando lista al servidor…"))
        self.win.manager.execute(self.network_id, "", "/raw LIST")

    def reset(self) -> None:
        self.model.removeRows(0, self.model.rowCount())
        self.status.setText(_("Solicitando lista al servidor…"))

    def add_batch(self, batch: ChannelListBatch) -> None:
        self.view.setSortingEnabled(False)
        for e in batch.entries:
            name = QStandardItem(e.channel)
            name.setData(e.channel.lower(), Qt.UserRole)
            users = QStandardItem(str(e.users))
            users.setData(e.users, Qt.UserRole)
            users.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            topic_text = formatting.strip(e.topic)
            topic = QStandardItem(topic_text)
            topic.setData(topic_text.lower(), Qt.UserRole)
            topic.setToolTip(topic_text)
            self.model.appendRow([name, users, topic])
        self.view.setSortingEnabled(True)
        n = self.model.rowCount()
        self.status.setText(_('{n} canales').format(n=n) + ("" if batch.finished else _(" (recibiendo…)")))
        if batch.finished:
            self.view.sortByColumn(1, Qt.DescendingOrder)

    def _filter(self) -> None:
        if hasattr(self.proxy, "beginFilterChange"):  # Qt >= 6.9
            self.proxy.beginFilterChange()
            self.proxy.min_users = self.min_users.value()
            self.proxy.setFilterFixedString(self.search.text())
            self.proxy.endFilterChange()
        else:
            self.proxy.min_users = self.min_users.value()
            self.proxy.setFilterFixedString(self.search.text())
            self.proxy.invalidateFilter()

    def _join(self, index) -> None:
        if not index.isValid():
            return
        src = self.proxy.mapToSource(index)
        chan = self.model.item(src.row(), 0).text()
        self.win.manager.execute(self.network_id, "", f"/join {chan}")
