"""Operator panel: channel modes, topic, bans (+b), exceptions (+e) and invite exceptions (+I)."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QFormLayout, QHBoxLayout, QHeaderView, QInputDialog, QLabel,
                               QLineEdit, QMessageBox, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem,
                               QTabWidget, QVBoxLayout, QWidget)
from ...i18n import N_, _

FLAG_MODES = [("i", N_("Solo por invitación (+i)")), ("m", N_("Moderado: solo hablan los que tienen voz (+m)")),
              ("n", N_("Sin mensajes desde fuera del canal (+n)")), ("t", N_("Solo los operadores cambian el tema (+t)")),
              ("s", N_("Secreto (+s)")), ("p", N_("Privado (+p)"))]
LIST_MODES = [("b", N_("Bans")), ("e", N_("Excepciones")), ("I", N_("Invitaciones"))]


class ChannelOpsDialog(QDialog):
    def __init__(self, window, network_id: str, key: str):
        super().__init__(window)
        self.win = window
        self.nid, self.key = network_id, key
        buf = window.buffers[(network_id, key)]
        self.chan = buf.name
        self.setWindowTitle(_('Opciones de {chan} — xIRC').format(chan=self.chan))
        self.resize(720, 520)
        self.lists: dict[str, QTableWidget] = {}
        tabs = QTabWidget()
        tabs.addTab(self._modes_tab(buf), _("Modos y tema"))
        for mode, label in LIST_MODES:
            tabs.addTab(self._list_tab(mode), _(label))
        close = QPushButton(_("Cerrar"))
        close.clicked.connect(self.accept)
        lay = QVBoxLayout(self)
        lay.addWidget(tabs)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(close)
        lay.addLayout(row)
        for mode, _u in LIST_MODES:
            self.refresh_list(mode)

    def _run(self, cmd: str) -> None:
        self.win.manager.execute(self.nid, self.key, cmd)

    def _modes_tab(self, buf) -> QWidget:
        w = QWidget()
        f = QFormLayout(w)
        self.topic = QLineEdit(buf.topic)
        set_topic = QPushButton(_("Cambiar tema"))
        set_topic.clicked.connect(lambda: self._run(f"/topic {self.chan} {self.topic.text()}"))
        row = QHBoxLayout()
        row.addWidget(self.topic, 1)
        row.addWidget(set_topic)
        f.addRow(_("Tema:"), row)
        current = buf.modes.split()[0].lstrip("+") if buf.modes else ""
        params = buf.modes.split()[1:] if buf.modes else []
        self.flags = {}
        for m, label in FLAG_MODES:
            c = QCheckBox(_(label))
            c.setChecked(m in current)
            self.flags[m] = c
            f.addRow("", c)
        self.key_edit = QLineEdit(params[current.index("k") - sum(1 for x in current[:current.index("k")] if x not in "kl")]
                                  if "k" in current and params else "")
        self.key_edit.setPlaceholderText(_("sin clave"))
        self.limit = QSpinBox()
        self.limit.setRange(0, 100000)
        self.limit.setSpecialValueText(_("sin límite"))
        if "l" in current:
            for p in params:
                if p.isdigit():
                    self.limit.setValue(int(p))
        f.addRow(_("Clave (+k):"), self.key_edit)
        f.addRow(_("Límite de usuarios (+l):"), self.limit)
        self._orig = (set(m for m in current if m in "imntsp"), self.key_edit.text(), self.limit.value())
        apply = QPushButton(_("Aplicar modos"))
        apply.setDefault(True)
        apply.clicked.connect(self._apply_modes)
        f.addRow("", apply)
        note = QLabel(_("Necesitas ser operador del canal. Los cambios se envían como un único /mode."))
        note.setObjectName("muted")
        f.addRow(note)
        return w

    def _apply_modes(self) -> None:
        old_flags, old_key, old_limit = self._orig
        new_flags = {m for m, c in self.flags.items() if c.isChecked()}
        plus, minus, pargs, margs = "", "", [], []
        for m in sorted(new_flags - old_flags):
            plus += m
        for m in sorted(old_flags - new_flags):
            minus += m
        key = self.key_edit.text().strip()
        if key != old_key:
            if old_key:
                minus += "k"
                margs.append(old_key)
            if key:
                plus += "k"
                pargs.append(key)
        lim = self.limit.value()
        if lim != old_limit:
            if lim:
                plus += "l"
                pargs.append(str(lim))
            else:
                minus += "l"
        if not plus and not minus:
            return
        modes = (f"+{plus}" if plus else "") + (f"-{minus}" if minus else "")
        self._run(f"/mode {self.chan} {modes} {' '.join(pargs + margs)}".strip())
        self._orig = (new_flags, key, lim)

    def _list_tab(self, mode: str) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        t = QTableWidget(0, 3)
        t.setHorizontalHeaderLabels([_("Máscara"), _("Puesto por"), _("Fecha")])
        t.verticalHeader().setVisible(False)
        t.setEditTriggers(QTableWidget.NoEditTriggers)
        t.setSelectionBehavior(QTableWidget.SelectRows)
        t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.lists[mode] = t
        add = QPushButton(_("Añadir…"))
        rem = QPushButton(_("Quitar seleccionados"))
        ref = QPushButton(_("Actualizar"))
        add.clicked.connect(lambda: self._add(mode))
        rem.clicked.connect(lambda: self._remove(mode))
        ref.clicked.connect(lambda: self.refresh_list(mode))
        row = QHBoxLayout()
        for b in (add, rem, ref):
            row.addWidget(b)
        row.addStretch()
        lay.addWidget(t)
        lay.addLayout(row)
        return w

    def refresh_list(self, mode: str) -> None:
        self.lists[mode].setRowCount(0)
        self._run(f"/raw MODE {self.chan} +{mode}")

    def add_entry(self, mode: str, mask: str, setter: str, when) -> None:
        t = self.lists.get(mode)
        if t is None:
            return
        r = t.rowCount()
        t.insertRow(r)
        for c, v in enumerate((mask, setter.split("!")[0], when.astimezone().strftime("%d/%m/%Y %H:%M") if when else "")):
            t.setItem(r, c, QTableWidgetItem(v))

    def _add(self, mode: str) -> None:
        mask, ok = QInputDialog.getText(self, _("xIRC"), _("Máscara (nick!usuario@host):"), text="*!*@")
        if ok and mask.strip():
            self._run(f"/mode {self.chan} +{mode} {mask.strip()}")
            self.add_entry(mode, mask.strip(), self.win.net_state.get(self.nid, {}).get("nick", ""), None)

    def _remove(self, mode: str) -> None:
        t = self.lists[mode]
        rows = sorted({i.row() for i in t.selectedIndexes()}, reverse=True)
        masks = [t.item(r, 0).text() for r in rows]
        if not masks:
            return
        if len(masks) > 3 and QMessageBox.question(self, _("xIRC"), _('¿Quitar {n_masks} entradas?').format(n_masks=len(masks))) != QMessageBox.Yes:
            return
        per = 3
        for i in range(0, len(masks), per):
            group = masks[i:i + per]
            self._run(f"/mode {self.chan} -{mode * len(group)} {' '.join(group)}")
        for r in rows:
            t.removeRow(r)
