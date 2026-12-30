"""Command palette (Ctrl+K): jump to any window, run any action or start a command."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QLineEdit, QListWidget, QListWidgetItem, QVBoxLayout
from ...i18n import _


def fuzzy_score(query: str, text: str) -> int | None:
    """Subsequence match; lower is better. None = no match."""
    q, t = query.lower(), text.lower()
    if not q:
        return 0
    if q in t:
        return t.index(q)
    pos, score = 0, 100
    for ch in q:
        i = t.find(ch, pos)
        if i < 0:
            return None
        score += i - pos
        pos = i + 1
    return score


class CommandPalette(QDialog):
    def __init__(self, window):
        super().__init__(window, Qt.Popup | Qt.FramelessWindowHint)
        self.win = window
        self.resize(560, 380)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText(_("Ir a una ventana, ejecutar una acción o escribir un /comando…"))
        self.list = QListWidget()
        lay = QVBoxLayout(self)
        lay.addWidget(self.edit)
        lay.addWidget(self.list)
        self.entries = self._entries()
        self.edit.textChanged.connect(self._filter)
        self.edit.returnPressed.connect(self._run)
        self.list.itemActivated.connect(lambda _u: self._run())
        self.edit.installEventFilter(self)
        self._filter("")

    def eventFilter(self, obj, e):
        if e.type() == e.Type.KeyPress and e.key() in (Qt.Key_Down, Qt.Key_Up):
            row = self.list.currentRow() + (1 if e.key() == Qt.Key_Down else -1)
            self.list.setCurrentRow(max(0, min(self.list.count() - 1, row)))
            return True
        return super().eventFilter(obj, e)

    def _entries(self) -> list[tuple[str, str, object]]:
        w = self.win
        out = []
        for (nid, key), buf in w.buffers.items():
            net = w.manager.network_name(nid)
            out.append((f"{buf.name or net}", _('Ventana · {net}').format(net=net), ("buffer", nid, key)))
        for aid, act in w._actions.items():
            label = act.text().replace("&", "")
            sc = act.shortcut().toString()
            out.append((label, _("Acción") + (f" · {sc}" if sc else ""), ("action", aid)))
        for n in w.manager.config.networks:
            out.append((_('Conectar a {name}').format(name=n.name), _("Red"), ("connect", n.id)))
        from ...core.commands import COMMANDS
        for name, info in sorted(COMMANDS.items()):
            out.append((f"/{name}", _(info.help), ("command", name)))
        return out

    def _filter(self, text: str) -> None:
        self.list.clear()
        t = text.strip()
        if t.startswith("/"):
            item = QListWidgetItem(_('Ejecutar  {t}').format(t=t))
            item.setData(Qt.UserRole, ("run", t))
            self.list.addItem(item)
        scored = []
        for label, hint, data in self.entries:
            sc = fuzzy_score(t, label)
            if sc is not None:
                scored.append((sc, label, hint, data))
        for sc, label, hint, data in sorted(scored, key=lambda x: (x[0], x[1].lower()))[:60]:
            item = QListWidgetItem(f"{label}    —  {hint}")
            item.setData(Qt.UserRole, data)
            self.list.addItem(item)
        if self.list.count():
            self.list.setCurrentRow(0)

    def _run(self) -> None:
        item = self.list.currentItem()
        if item is None:
            return
        data = item.data(Qt.UserRole)
        self.close()
        w = self.win
        kind = data[0]
        if kind == "buffer":
            w.select_buffer(data[1], data[2])
        elif kind == "action":
            w._trigger(data[1])
        elif kind == "connect":
            w.connect_network(data[1])
        elif kind == "command":
            w.input.setText(f"/{data[1]} ")
            w.input.setFocus()
        elif kind == "run":
            w._submit(data[1])
