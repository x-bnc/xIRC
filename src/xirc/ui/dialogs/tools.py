"""Tool windows: DCC transfers, URL grabber, watched nicks and plugins."""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QFileDialog, QHBoxLayout, QHeaderView,
                               QInputDialog, QLabel, QLineEdit, QMessageBox, QProgressBar, QPushButton,
                               QTableWidget, QTableWidgetItem, QVBoxLayout)

from ...core.dcc import FINAL_STATES, DccInfo, human_size
from ...core.plugin_catalog import version_key
from ...i18n import N_, _

STATE_LABELS = {"offered": N_("Pendiente"), "waiting": N_("Esperando"), "connecting": N_("Conectando"), "resuming": N_("Reanudando"),
                "active": N_("En curso"), "done": N_("Completada"), "failed": N_("Fallida"), "cancelled": N_("Cancelada"),
                "rejected": N_("Rechazada")}
KIND_LABELS = {"send": N_("Envío"), "recv": N_("Recepción"), "chat": N_("Chat")}


def _table(headers: list[str], stretch: int) -> QTableWidget:
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().setVisible(False)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    t.horizontalHeader().setSectionResizeMode(stretch, QHeaderView.Stretch)
    t.horizontalHeader().setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    return t


class DccWindow(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.win = window
        self.setWindowTitle(_("Transferencias DCC — xIRC"))
        self.resize(820, 380)
        self.rows: dict[int, int] = {}
        self.infos: dict[int, DccInfo] = {}
        self.table = _table(["#", _("Tipo"), _("Nick"), _("Archivo"), _("Tamaño"), _("Progreso"), _("Velocidad"), _("Estado")], 3)
        self.table.itemSelectionChanged.connect(self._update_buttons)
        self.table.doubleClicked.connect(lambda _u: self._open_file())
        self.b_accept = QPushButton(_("Aceptar"))
        self.b_reject = QPushButton(_("Rechazar"))
        self.b_cancel = QPushButton(_("Cancelar"))
        self.b_open = QPushButton(_("Abrir"))
        self.b_folder = QPushButton(_("Abrir carpeta de descargas"))
        self.b_clear = QPushButton(_("Quitar terminadas"))
        self.b_accept.clicked.connect(lambda: self._act("accept"))
        self.b_reject.clicked.connect(lambda: self._act("reject"))
        self.b_cancel.clicked.connect(lambda: self._act("cancel"))
        self.b_open.clicked.connect(self._open_file)
        self.b_folder.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.win.manager.dcc.download_dir()))))
        self.b_clear.clicked.connect(self._clear)
        row = QHBoxLayout()
        for b in (self.b_accept, self.b_reject, self.b_cancel, self.b_open):
            row.addWidget(b)
        row.addStretch()
        row.addWidget(self.b_clear)
        row.addWidget(self.b_folder)
        lay = QVBoxLayout(self)
        lay.addWidget(self.table)
        lay.addLayout(row)
        self._update_buttons()

    def update_info(self, info: DccInfo) -> None:
        self.infos[info.id] = info
        r = self.rows.get(info.id)
        if r is None:
            r = self.table.rowCount()
            self.table.insertRow(r)
            self.rows[info.id] = r
            bar = QProgressBar()
            bar.setMinimumWidth(110)
            bar.setRange(0, 1000)
            bar.setTextVisible(True)
            self.table.setCellWidget(r, 5, bar)
        vals = [str(info.id), _(KIND_LABELS.get(info.kind, info.kind)), info.nick,
                info.filename if info.kind != "chat" else "—", human_size(info.size) if info.size else "—", None,
                f"{human_size(int(info.speed))}/s" if info.state == "active" and info.kind != "chat" else "",
                _(STATE_LABELS.get(info.state, info.state)) + (f": {info.error}" if info.error else "")]
        for c, v in enumerate(vals):
            if v is None:
                continue
            item = QTableWidgetItem(v)
            item.setToolTip(info.path or v)
            self.table.setItem(r, c, item)
        bar = self.table.cellWidget(r, 5)
        if info.size:
            bar.setValue(int(1000 * min(info.transferred, info.size) / info.size))
            bar.setFormat(f"{100 * min(info.transferred, info.size) // info.size}%")
        else:
            bar.setValue(1000 if info.state == "done" else 0)
            bar.setFormat("")
        self._update_buttons()

    def _selected(self) -> DccInfo | None:
        rows = {i.row() for i in self.table.selectedIndexes()}
        for tid, r in self.rows.items():
            if r in rows:
                return self.infos.get(tid)
        return None

    def _update_buttons(self) -> None:
        i = self._selected()
        self.b_accept.setEnabled(bool(i and i.state == "offered"))
        self.b_reject.setEnabled(bool(i and i.state == "offered"))
        self.b_cancel.setEnabled(bool(i and i.state not in FINAL_STATES and i.state != "offered"))
        self.b_open.setEnabled(bool(i and i.kind == "recv" and i.state == "done"))

    def _act(self, what: str) -> None:
        i = self._selected()
        if i:
            self.win.manager.dcc_call(what, i.id)

    def _open_file(self) -> None:
        i = self._selected()
        if i and i.kind == "recv" and i.state == "done" and i.path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(i.path))

    def _clear(self) -> None:
        self.win.manager.dcc_call("clear_finished")
        keep = {tid: i for tid, i in self.infos.items() if i.state not in FINAL_STATES}
        self.table.setRowCount(0)
        self.rows.clear()
        self.infos.clear()
        for i in keep.values():
            self.update_info(i)


class UrlGrabberWindow(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.win = window
        self.setWindowTitle(_("Capturador de URL — xIRC"))
        self.resize(820, 420)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText(_("Filtrar…"))
        self.filter.textChanged.connect(self.refresh)
        self.table = _table([_("Hora"), _("Red"), _("Ventana"), _("Nick"), _("URL")], 4)
        self.table.doubleClicked.connect(lambda _u: self._open())
        b_open = QPushButton(_("Abrir"))
        b_copy = QPushButton(_("Copiar"))
        b_save = QPushButton(_("Guardar…"))
        b_clear = QPushButton(_("Vaciar"))
        b_open.clicked.connect(self._open)
        b_copy.clicked.connect(self._copy)
        b_save.clicked.connect(self._save)
        b_clear.clicked.connect(self._clear)
        row = QHBoxLayout()
        for b in (b_open, b_copy, b_save):
            row.addWidget(b)
        row.addStretch()
        row.addWidget(b_clear)
        lay = QVBoxLayout(self)
        lay.addWidget(self.filter)
        lay.addWidget(self.table)
        lay.addLayout(row)
        self.refresh()

    def refresh(self) -> None:
        f = self.filter.text().lower()
        rows = [u for u in reversed(self.win.urls) if not f or any(f in str(x).lower() for x in u[1:])]
        self.table.setRowCount(len(rows))
        for r, (t, net, buf, nick, url) in enumerate(rows):
            for c, v in enumerate((t.astimezone().strftime("%d/%m %H:%M"), net, buf, nick, url)):
                self.table.setItem(r, c, QTableWidgetItem(v))

    def _url(self) -> str | None:
        r = self.table.currentRow()
        item = self.table.item(r, 4) if r >= 0 else None
        return item.text() if item else None

    def _open(self) -> None:
        u = self._url()
        if u:
            QDesktopServices.openUrl(QUrl(u if "://" in u else "http://" + u))

    def _copy(self) -> None:
        u = self._url()
        if u:
            QGuiApplication.clipboard().setText(u)

    def _save(self) -> None:
        path, _u = QFileDialog.getSaveFileName(self, _("Guardar URL"), "urls.txt", _("Texto (*.txt)"))
        if path:
            try:
                Path(path).write_text("\n".join(u[4] for u in self.win.urls) + "\n", encoding="utf-8")
            except OSError as exc:
                QMessageBox.warning(self, _("xIRC"), _('No se pudo guardar: {exc}').format(exc=exc))

    def _clear(self) -> None:
        self.win.urls.clear()
        self.refresh()


class NotifyWindow(QDialog):
    """Watched nicks (MONITOR, or ISON polling when the server lacks MONITOR)."""

    def __init__(self, window):
        super().__init__(window)
        self.win = window
        self.setWindowTitle(_("Usuarios vigilados — xIRC"))
        self.resize(560, 360)
        self.network = QComboBox()
        self.network.currentIndexChanged.connect(self.refresh)
        self.table = _table([_("Nick"), _("Estado"), _("Último cambio")], 0)
        self.table.doubleClicked.connect(lambda _u: self._query())
        b_add = QPushButton(_("Añadir…"))
        b_rem = QPushButton(_("Quitar"))
        b_query = QPushButton(_("Abrir privado"))
        b_add.clicked.connect(self._add)
        b_rem.clicked.connect(self._remove)
        b_query.clicked.connect(self._query)
        top = QHBoxLayout()
        top.addWidget(QLabel(_("Red:")))
        top.addWidget(self.network, 1)
        row = QHBoxLayout()
        for b in (b_add, b_rem, b_query):
            row.addWidget(b)
        row.addStretch()
        lay = QVBoxLayout(self)
        lay.addLayout(top)
        lay.addWidget(self.table)
        lay.addLayout(row)
        note = QLabel(_("Se avisa cuando un nick vigilado se conecta o desconecta. Usa MONITOR si el servidor lo "
                      "admite; si no, se consulta con ISON cada minuto."))
        note.setWordWrap(True)
        note.setObjectName("muted")
        lay.addWidget(note)
        self.fill_networks()

    def fill_networks(self) -> None:
        cur = self.network.currentData()
        self.network.blockSignals(True)
        self.network.clear()
        for n in self.win.manager.config.networks:
            self.network.addItem(n.name, n.id)
        if cur:
            i = self.network.findData(cur)
            if i >= 0:
                self.network.setCurrentIndex(i)
        elif self.win.current:
            i = self.network.findData(self.win.current[0])
            if i >= 0:
                self.network.setCurrentIndex(i)
        self.network.blockSignals(False)
        self.refresh()

    def refresh(self) -> None:
        nid = self.network.currentData()
        net = self.win.manager.config.network(nid) if nid else None
        nicks = list(net.monitor) if net else []
        self.table.setRowCount(len(nicks))
        for r, nick in enumerate(nicks):
            st = self.win.monitor_status.get((nid, nick.lower()))
            state = "—" if st is None else (_("Conectado") if st[0] else _("Desconectado"))
            when = st[1].strftime("%d/%m %H:%M") if st else ""
            for c, v in enumerate((nick, state, when)):
                self.table.setItem(r, c, QTableWidgetItem(v))

    def _nick(self) -> str | None:
        item = self.table.item(self.table.currentRow(), 0) if self.table.currentRow() >= 0 else None
        return item.text() if item else None

    def _add(self) -> None:
        nid = self.network.currentData()
        if not nid:
            return
        nick, ok = QInputDialog.getText(self, _("xIRC"), _("Nick que vigilar:"))
        nick = nick.strip()
        if not ok or not nick:
            return
        from ...config.settings import valid_nick
        if not valid_nick(nick):
            QMessageBox.warning(self, _("xIRC"), _("Nick no válido"))
            return
        net = self.win.manager.config.network(nid)
        if self.win.net_state.get(nid, {}).get("state") and self.win.is_connected(nid):
            self.win.manager.execute(nid, "", f"/monitor +{nick}")
        elif net and nick not in net.monitor:
            net.monitor.append(nick)
            self.win.manager.save_config()
        self.win.app.processEvents()
        self.refresh()

    def _remove(self) -> None:
        nid, nick = self.network.currentData(), self._nick()
        if not nid or not nick:
            return
        net = self.win.manager.config.network(nid)
        if self.win.is_connected(nid):
            self.win.manager.execute(nid, "", f"/monitor -{nick}")
        if net:
            net.monitor = [n for n in net.monitor if n != nick]
            self.win.manager.save_config()
        self.refresh()

    def _query(self) -> None:
        nid, nick = self.network.currentData(), self._nick()
        if nid and nick and self.win.is_connected(nid):
            self.win.manager.open_query(nid, nick)


class PluginsWindow(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.win = window
        self.setWindowTitle(_("Plugins — xIRC"))
        self.resize(700, 380)
        self.table = _table([_("Plugin"), _("Versión"), _("Lenguaje"), _("Estado"), _("Descripción")], 4)
        b_load = QPushButton(_("Cargar"))
        b_unload = QPushButton(_("Descargar"))
        b_reload = QPushButton(_("Recargar"))
        b_install = QPushButton(_("Instalar desde archivo…"))
        b_catalog = QPushButton(_("Catálogo…"))
        b_catalog.clicked.connect(self._catalog)
        b_folder = QPushButton(_("Abrir carpeta"))
        b_load.clicked.connect(lambda: self._act("load"))
        b_unload.clicked.connect(lambda: self._act("unload"))
        b_reload.clicked.connect(lambda: self._act("reload"))
        b_install.clicked.connect(self._install)
        b_folder.clicked.connect(self._open_folder)
        row = QHBoxLayout()
        for b in (b_load, b_unload, b_reload):
            row.addWidget(b)
        row.addStretch()
        row.addWidget(b_catalog)
        row.addWidget(b_install)
        row.addWidget(b_folder)
        warn = QLabel(_("Los plugins en Python se ejecutan con tus mismos permisos; los de Lua y JavaScript "
                        "no pueden acceder a archivos ni a la red. Instala solo plugins de fuentes en las que "
                        "confíes. Guía: docs/PLUGINS.md"))
        warn.setWordWrap(True)
        warn.setObjectName("muted")
        lay = QVBoxLayout(self)
        lay.addWidget(self.table)
        lay.addLayout(row)
        lay.addWidget(warn)
        self.refresh()

    def refresh(self) -> None:
        host = self.win.manager.plugins
        loaded = {p.path.resolve(): p for p in host.plugins.values()}
        rows = []
        lang = {".py": "Python", ".lua": "Lua", ".js": "JavaScript"}
        for p in loaded.values():
            rows.append((p.name, p.version, p.language, _("Cargado"), p.description))
        for path in host.available():
            if path.resolve() not in loaded:
                rows.append((path.stem, "", lang.get(path.suffix, ""), _("Sin cargar"), ""))
        self.table.setRowCount(len(rows))
        for r, vals in enumerate(rows):
            for c, v in enumerate(vals):
                self.table.setItem(r, c, QTableWidgetItem(v))

    def _name(self) -> str | None:
        item = self.table.item(self.table.currentRow(), 0) if self.table.currentRow() >= 0 else None
        return item.text() if item else None

    def _act(self, what: str) -> None:
        name = self._name()
        if name:
            self.win.manager.plugin_call(what, name)

    def _install(self) -> None:
        path, _u = QFileDialog.getOpenFileName(self, _("Instalar plugin"), "",
                                               _("Plugins") + " (*.py *.lua *.js)")
        if not path:
            return
        if QMessageBox.question(self, _("xIRC"), _("Un plugin puede leer tus archivos y conversaciones y ejecutar "
                                "programas. ¿Confías en este archivo?")) != QMessageBox.Yes:
            return
        d = self.win.manager.plugins.directory
        if d is None:
            QMessageBox.warning(self, _("xIRC"), _("No hay carpeta de plugins configurada"))
            return
        d.mkdir(parents=True, exist_ok=True)
        dest = d / Path(path).name
        if dest.exists() and QMessageBox.question(self, _("xIRC"), _('Ya existe {name}. ¿Sustituirlo?').format(name=dest.name)) != QMessageBox.Yes:
            return
        try:
            dest.write_bytes(Path(path).read_bytes())
            if os.name == "posix":
                os.chmod(dest, 0o600)
        except OSError as exc:
            QMessageBox.warning(self, _("xIRC"), _('No se pudo copiar: {exc}').format(exc=exc))
            return
        loaded = {p.path.resolve() for p in self.win.manager.plugins.plugins.values()}
        if dest.resolve() in loaded:
            self.win.manager.plugin_call("reload", dest.stem)
        else:
            self.win.manager.plugin_call("load", str(dest))

    def _catalog(self) -> None:
        d = CatalogDialog(self.win, self)
        d.exec()
        self.refresh()

    def _open_folder(self) -> None:
        d = self.win.manager.plugins.directory
        if d is None:
            return
        d.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(d)))


class CatalogDialog(QDialog):
    """Browse and install plugins from the configured catalog."""

    def __init__(self, window, parent=None):
        super().__init__(parent or window)
        self.win = window
        self.entries = []
        self.setWindowTitle(_("Catálogo de plugins — xIRC"))
        self.resize(820, 420)
        self.table = _table([_("Plugin"), _("Versión"), _("Lenguaje"), _("Permisos"), _("Estado"),
                             _("Descripción")], 5)
        self.status = QLabel(_("Descargando el catálogo…"))
        self.status.setObjectName("muted")
        self.status.setWordWrap(True)
        self.b_install = QPushButton(_("Instalar o actualizar"))
        self.b_install.setDefault(True)
        self.b_install.setEnabled(False)
        self.b_install.clicked.connect(self._install)
        self.b_all = QPushButton(_("Actualizar todos"))
        self.b_all.setEnabled(False)
        self.b_all.clicked.connect(self._update_all)
        b_close = QPushButton(_("Cerrar"))
        b_close.clicked.connect(self.accept)
        row = QHBoxLayout()
        row.addWidget(self.status, 1)
        row.addWidget(self.b_all)
        row.addWidget(self.b_install)
        row.addWidget(b_close)
        lay = QVBoxLayout(self)
        lay.addWidget(self.table)
        lay.addLayout(row)
        from concurrent.futures import ThreadPoolExecutor
        from PySide6.QtCore import QTimer
        from ...core.plugin_catalog import CatalogError, fetch_index
        url = window.prefs.plugin_catalog_url

        def work():
            try:
                return fetch_index(url), ""
            except CatalogError as exc:
                return [], str(exc)
        fut = ThreadPoolExecutor(max_workers=1).submit(work)
        fut.add_done_callback(lambda f: QTimer.singleShot(0, self, lambda: self._loaded(*f.result())))

    def _installed_version(self, entry) -> str | None:
        host = self.win.manager.plugins
        p = host.plugins.get(entry.id)
        if p is not None:
            return p.version
        d = host.directory
        return "" if d is not None and (d / entry.file).exists() else None

    def _loaded(self, entries, err: str) -> None:
        if err:
            self.status.setText(_("No se pudo abrir el catálogo: {err}").format(err=err))
            return
        self.entries = entries
        self.table.setRowCount(len(entries))
        from ...core.plugins import PERMISSIONS
        for r, e in enumerate(entries):
            inst = self._installed_version(e)
            state = (_("No instalado") if inst is None else
                     _("Actualización disponible") if inst and version_key(e.version) > version_key(inst)
                     else _("Instalado"))
            perms = ", ".join(e.permissions) or _("ninguno")
            vals = (e.name, e.version, e.language.capitalize(), perms, state, e.description)
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if c == 3:
                    it.setToolTip("\n".join(f"{p}: {_(PERMISSIONS[p])}" for p in e.permissions))
                self.table.setItem(r, c, it)
        self.status.setText(_("{n} plugins en el catálogo").format(n=len(entries)))
        self.b_install.setEnabled(bool(entries))
        self.b_all.setEnabled(bool(self._updates()))

    def _updates(self):
        from ...core.plugin_catalog import updates_for
        host = self.win.manager.plugins
        return updates_for(self.entries, {pid: (p.version, p.path) for pid, p in host.plugins.items()})

    def _update_all(self) -> None:
        """Every plugin with a newer version in the catalog, after showing what each one may do."""
        from ...core.plugin_catalog import CatalogError, install
        from ...core.plugins import PERMISSIONS
        ups = self._updates()
        if not ups:
            return
        lines = []
        for u in ups:
            perms = ", ".join(_(PERMISSIONS[p]) for p in u.entry.permissions) or _("ninguno")
            lines.append(f"• {u.entry.name} {u.installed} → {u.entry.version}"
                         + ("" if u.automatic else "  " + _("(pide permisos nuevos: {perms})").format(perms=perms)))
        if QMessageBox.question(self, _("Actualizar plugins"), _("¿Actualizar estos plugins?\n\n{list}")
                                .format(list="\n".join(lines))) != QMessageBox.Yes:
            return
        d = self.win.manager.plugins.directory
        failed = []
        for u in ups:
            try:
                install(u.entry, d)
                self.win.manager.plugin_call("reload", u.entry.id)
            except CatalogError as exc:
                failed.append(f"{u.entry.name}: {exc}")
        if failed:
            QMessageBox.warning(self, _("xIRC"), "\n".join(failed))
        self.status.setText(_("Plugins actualizados: {n}").format(n=len(ups) - len(failed)))
        self._loaded(self.entries, "")

    def _install(self) -> None:
        from ...core.plugin_catalog import CatalogError, install
        from ...core.plugins import PERMISSIONS
        r = self.table.currentRow()
        if r < 0 or r >= len(self.entries):
            return
        e = self.entries[r]
        perms = "\n".join(f"• {_(PERMISSIONS[p])}" for p in e.permissions) or _("• ninguno")
        warn = (_("Los plugins en Python pueden además leer tus archivos y ejecutar programas.")
                if e.language == "python" else _("Este plugin no puede acceder a tus archivos ni a la red."))
        if QMessageBox.question(self, _("Instalar plugin"), _("¿Instalar {name} {v} ({lang})?\n\nPodrá:\n{perms}\n\n{warn}")
                                .format(name=e.name, v=e.version, lang=e.language, perms=perms, warn=warn)) != QMessageBox.Yes:
            return
        d = self.win.manager.plugins.directory
        if d is None:
            QMessageBox.warning(self, _("xIRC"), _("No hay carpeta de plugins configurada"))
            return
        try:
            dest = install(e, d)
        except CatalogError as exc:
            QMessageBox.warning(self, _("xIRC"), str(exc))
            return
        if e.id in self.win.manager.plugins.plugins:
            self.win.manager.plugin_call("reload", e.id)
        else:
            self.win.manager.plugin_call("load", str(dest))
        self.status.setText(_("{name} instalado").format(name=e.name))
        self._loaded(self.entries, "")
