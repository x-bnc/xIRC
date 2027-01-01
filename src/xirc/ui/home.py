"""Start page: what xIRC shows in the middle when no conversation is open.

It says in plain words what can be done next (connect to a network, use an xBNC, join a channel, bring the
networks from another client) and lists the saved networks with a button to connect each one."""
from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QSizePolicy,
                               QVBoxLayout, QWidget)

from ..core.events import ConnState
from ..i18n import _


class HomeCard(QPushButton):
    """A big button with a title and one line that explains it."""

    def __init__(self, title: str, text: str, parent=None, min_height: int = 86):
        super().__init__(parent)
        self.setObjectName("homeCard")
        self.min_height = min_height
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(title)
        self.setAccessibleDescription(text)
        sp = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        sp.setHeightForWidth(True)               # titles and texts wrap: the card grows to fit them
        self.setSizePolicy(sp)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(18, 14, 18, 14)
        lay.setSpacing(4)
        self.title_label = QLabel(title)
        self.title_label.setObjectName("homeCardTitle")
        self.title_label.setWordWrap(True)
        self.text_label = QLabel(text)
        self.text_label.setObjectName("muted")
        self.text_label.setWordWrap(True)
        for lbl in (self.title_label, self.text_label):
            lbl.setAttribute(Qt.WA_TransparentForMouseEvents)
            lay.addWidget(lbl)
        lay.addStretch(1)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return max(self.min_height, self.layout().totalHeightForWidth(width))

    def sizeHint(self):
        from PySide6.QtCore import QSize
        w = max(260, self.layout().sizeHint().width())
        return QSize(w, self.heightForWidth(w))

    def minimumSizeHint(self):
        from PySide6.QtCore import QSize
        return QSize(200, self.min_height)


class HomePage(QScrollArea):
    add_network = Signal()
    add_xbnc = Signal()
    join_channel = Signal()
    import_other = Signal()
    connect_network = Signal(str)
    open_network = Signal(str)
    edit_network = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("home")
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        body = QWidget()
        body.setObjectName("homeBody")
        body.setAttribute(Qt.WA_StyledBackground, True)
        self.setWidget(body)
        outer = QHBoxLayout(body)
        outer.setContentsMargins(24, 32, 24, 24)
        col = QVBoxLayout()
        col.setSpacing(14)
        outer.addStretch(1)
        outer.addLayout(col, 8)
        outer.addStretch(1)
        self.greeting = QLabel(_("Te damos la bienvenida a xIRC"))
        self.greeting.setObjectName("homeTitle")
        self.subtitle = QLabel(_("¿Qué quieres hacer?"))
        self.subtitle.setObjectName("muted")
        col.addWidget(self.greeting)
        col.addWidget(self.subtitle)
        grid = QGridLayout()
        grid.setSpacing(12)
        self.card_network = HomeCard(_("Conectarme a una red IRC"),
                                     _("Elige una red de la lista o escribe su dirección. Tarda un minuto."))
        self.card_xbnc = HomeCard(_("Usar mi xBNC"),
                                  _("Sigue conectado aunque cierres xIRC, con tu historial en todos tus dispositivos."))
        self.card_join = HomeCard(_("Entrar en un canal"),
                                  _("Escribe su nombre o búscalo en la lista de canales de la red."))
        self.card_import = HomeCard(_("Traer mis redes de otro cliente"),
                                    _("Importa las redes, los nicks y los canales que ya tienes configurados."))
        self.card_network.clicked.connect(self.add_network)
        self.card_xbnc.clicked.connect(self.add_xbnc)
        self.card_join.clicked.connect(self.join_channel)
        self.card_import.clicked.connect(self.import_other)
        grid.addWidget(self.card_network, 0, 0)
        grid.addWidget(self.card_xbnc, 0, 1)
        grid.addWidget(self.card_join, 1, 0)
        grid.addWidget(self.card_import, 1, 1)
        col.addLayout(grid)
        head = QLabel(_("Mis redes"))
        head.setObjectName("homeSection")
        col.addSpacing(8)
        col.addWidget(head)
        self.list_box = QVBoxLayout()
        self.list_box.setSpacing(6)
        col.addLayout(self.list_box)
        self.empty = QLabel(_("Todavía no tienes redes. Pulsa «Conectarme a una red IRC» para añadir la primera."))
        self.empty.setObjectName("muted")
        self.empty.setWordWrap(True)
        col.addWidget(self.empty)
        col.addSpacing(8)
        self.tip = QLabel(_("Consejo: pulsa Ctrl+P para buscar cualquier canal, persona u opción, y Ctrl+J para "
                            "entrar en un canal."))
        self.tip.setObjectName("muted")
        self.tip.setWordWrap(True)
        col.addWidget(self.tip)
        col.addStretch(1)
        self.rows: dict[str, QPushButton] = {}

    def refresh(self, networks, states: dict, nick: str = "", any_connected: bool = False) -> None:
        """networks: [(id, name, kind)]; states: id -> ConnState."""
        self.greeting.setText(_("Hola, {nick}").format(nick=nick) if nick else _("Te damos la bienvenida a xIRC"))
        self.card_join.setEnabled(any_connected)
        self.card_join.title_label.setEnabled(any_connected)
        self.card_join.text_label.setText(_("Escribe su nombre o búscalo en la lista de canales de la red.") if any_connected
                                    else _("Primero conéctate a una red."))
        while self.list_box.count():
            item = self.list_box.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.rows = {}
        for nid, name, kind in networks:
            state = states.get(nid, ConnState.DISCONNECTED)
            row = QFrame()
            row.setObjectName("homeRow")
            row.setAttribute(Qt.WA_StyledBackground, True)
            h = QHBoxLayout(row)
            h.setContentsMargins(14, 8, 10, 8)
            label = QLabel(name + ("  ·  xBNC" if kind == "xbnc" else ""))
            label.setObjectName("homeRowName")
            status = QLabel(_("Conectada") if state == ConnState.CONNECTED
                            else _("Conectando…") if state in (ConnState.CONNECTING, ConnState.REGISTERING)
                            else _("Sin conectar"))
            status.setObjectName("muted")
            edit = QPushButton(_("Editar"))
            edit.setAccessibleName(_("Editar {name}").format(name=name))
            edit.clicked.connect(lambda _u=False, n=nid: self.edit_network.emit(n))
            if state == ConnState.DISCONNECTED:
                go = QPushButton(_("Conectar"))
                go.clicked.connect(lambda _u=False, n=nid: self.connect_network.emit(n))
            else:
                go = QPushButton(_("Abrir"))
                go.clicked.connect(lambda _u=False, n=nid: self.open_network.emit(n))
            go.setAccessibleName(f"{go.text()} {name}")
            h.addWidget(label)
            h.addWidget(status)
            h.addStretch(1)
            h.addWidget(edit)
            h.addWidget(go)
            self.list_box.addWidget(row)
            self.rows[nid] = go
        self.empty.setVisible(not networks)


class HintBar(QFrame):
    """A short line above the writing field that says what to do next, with up to two buttons."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("hintBar")
        self.setAttribute(Qt.WA_StyledBackground, True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 8, 8, 8)
        self.label = QLabel()
        self.label.setWordWrap(True)
        self.primary = QPushButton()
        self.primary.setDefault(True)
        self.secondary = QPushButton()
        lay.addWidget(self.label, 1)
        lay.addWidget(self.secondary)
        lay.addWidget(self.primary)
        self._slots: dict = {}
        self.hide()

    def show_hint(self, text: str, primary: str, on_primary, secondary: str = "", on_secondary=None) -> None:
        self.label.setText(text)
        for button, title, slot in ((self.primary, primary, on_primary), (self.secondary, secondary, on_secondary)):
            old = self._slots.pop(button, None)
            if old is not None:
                button.clicked.disconnect(old)
            button.setText(title)
            button.setVisible(bool(title))
            if slot is not None:
                def run(_checked=False, fn=slot):
                    fn()
                button.clicked.connect(run)
                self._slots[button] = run
        self.show()
