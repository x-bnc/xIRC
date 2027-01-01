"""Main window: wires panels, dialogs and core events together."""
from __future__ import annotations

import logging
import sys
import threading
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import unquote

from PySide6.QtCore import QByteArray, QEvent, QObject, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QAction, QActionGroup, QColor, QDesktopServices, QFont, QFontDatabase, QGuiApplication, QIcon,
                           QKeySequence, QPixmap, QShortcut, QTextDocument)
from PySide6.QtWidgets import (QApplication, QFileDialog, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                               QMainWindow, QMenu, QMessageBox, QPushButton, QSplitter, QSystemTrayIcon,
                               QToolBar, QToolButton, QVBoxLayout, QWidget, QCheckBox, QSizePolicy)

from .. import APP_NAME, COPYRIGHT, __version__
from ..config.paths import Paths
from ..config.settings import ChannelPrefs, ConfigStore
from ..core import events as ev
from ..core.commands import COMMANDS
from ..core.events import BufferKind, ConnState
from ..core.manager import Manager
from ..core.session import ACTIVE, SERVER
from ..protocol import formatting
from ..protocol.isupport import casefold
from .actions import ACTIONS, shortcut_for
from .buffers import (ACTIVITY_EVENT, ACTIVITY_HIGHLIGHT, ACTIVITY_MESSAGE, ACTIVITY_NONE, Buffer,
                      new_document)
from .dialogs.channel_list import ChannelListDialog
from .dialogs.network_list import NetworkListDialog
from .dialogs.preferences import PreferencesDialog
from .input_line import InputLine
from .panels import STATE_COLORS, ChatView, NetworkTree, UserList
from .emoji import replace_shortcodes
from . import render
from .render import render_line
from .features import FeaturesMixin
from .theme import apply_theme, logo_path
from . import icons
from .icons import ICON_SIZE
from ..i18n import N_, _, language

log = logging.getLogger(__name__)

STATE_TEXT = {ConnState.CONNECTED: N_("Conectado"), ConnState.CONNECTING: N_("Conectando"),
              ConnState.REGISTERING: N_("Registrando"), ConnState.RECONNECTING: N_("Reconectando"),
              ConnState.DISCONNECTED: N_("Desconectado")}
JOINPART = {"join", "part", "quit"}
MESSAGE_KINDS = {"privmsg", "action", "notice"}

from .. import WEBSITE as _SITE, XBNC_WEBSITE

WEBSITE = _SITE + "/"


def website_url(page: str = "") -> str:
    """The xIRC website (irc.xbnc.org) in the interface language: Spanish pages under /es/, English otherwise."""
    return WEBSITE + ("es/" if language() == "es" else "") + page


def tray_icon(style: str = "color") -> QIcon:
    """The icon next to the clock: the mark alone, filling the space (the app's tile would halve it), in every
    size a desktop may ask for (16 px on Windows, 22–24 on Linux, twice that on high-density screens). *style*:
    color, light (white, for dark bars) or dark (black, for light bars)."""
    prefix = {"light": "tray-light-", "dark": "tray-dark-"}.get(style, "tray-")
    icon = QIcon()
    for size in (16, 20, 22, 24, 32, 44, 48, 64, 128):
        path = resource_path(f"{prefix}{size}.png")
        if path.exists():
            icon.addFile(str(path), QSize(size, size))
    if style == "dark" and sys.platform == "darwin":
        icon.setIsMask(True)               # macOS: a template image, drawn in the menu bar's own color
    return icon if not icon.isNull() else QIcon(str(resource_path("icon.png")))


def about_html() -> str:
    """The About window: what xIRC is, its author, and the copyright and license."""
    gpl = "<a href='https://www.gnu.org/licenses/gpl-3.0.html'>GPL&#8209;3.0&#8209;or&#8209;later</a>"
    return (
        f"<h3>{APP_NAME} v{__version__}</h3>"
        + "<p>" + _("Cliente IRC moderno, multiplataforma y de código abierto, hecho para {xbnc}.").format(
            xbnc=f"<a href='{XBNC_WEBSITE}'>xBNC</a>") + "</p>"
        + f"<p>{COPYRIGHT} · " + _("Software libre con licencia {license}").format(license=gpl) + "</p>"
        + f"<p><a href='{_SITE}'>{_SITE.removeprefix('https://')}</a> · "
        + "<a href='https://github.com/x-bnc/xIRC'>github.com/x-bnc/xIRC</a></p>")


class _EventPump(QObject):
    """Queue between the network thread and the GUI thread. The interface handles the queued events in
    slices of at most SLICE_S seconds and lets Qt paint and read the keyboard between slices, so a burst
    (a bouncer replaying hours of history on 6 networks) never freezes the window. Order is kept."""
    SLICE_S = 0.03
    _wake = Signal()

    def __init__(self):
        super().__init__()
        self._queue: deque = deque()
        self._lock = threading.Lock()
        self._scheduled = False
        self._handlers: list = []
        self._wake.connect(self._drain, Qt.QueuedConnection)

    def connect(self, handler, _connection_type=None) -> None:
        self._handlers.append(handler)

    def emit(self, ev) -> None:                     # any thread
        with self._lock:
            self._queue.append(ev)
            if self._scheduled:
                return
            self._scheduled = True
        self._wake.emit()

    def pending(self) -> int:
        return len(self._queue)

    def _drain(self) -> None:                       # GUI thread
        end = time.perf_counter() + self.SLICE_S
        while True:
            with self._lock:
                if not self._queue:
                    self._scheduled = False
                    return
                ev = self._queue.popleft()
            for handler in self._handlers:
                try:
                    handler(ev)
                except Exception:                    # one bad event must not stop the others: it goes to
                    sys.excepthook(*sys.exc_info())  # the same place as any error (log + crash report)
            if time.perf_counter() >= end:
                QTimer.singleShot(0, self._drain)    # paint and input first, then the rest
                return


class Bridge:
    """Moves core events from the network thread to the GUI thread (bridge.event.emit / .connect)."""

    def __init__(self):
        self.event = _EventPump()


def resource_path(name: str) -> Path:
    return Path(__file__).resolve().parent.parent / "resources" / name


class MainWindow(FeaturesMixin, QMainWindow):
    spell_ready = Signal()

    def __init__(self, manager: Manager, paths: Paths, app: QApplication):
        super().__init__()
        self.manager = manager
        self.paths = paths
        self.app = app
        self.prefs = manager.config.preferences
        self.buffers: dict[tuple[str, str], Buffer] = {}
        self.net_state: dict[str, dict] = {}
        self._closed_networks: set[str] = set()   # closed by the user: their late events are ignored
        self.current: tuple[str, str] | None = None
        self.channel_list_dialogs: dict[str, ChannelListDialog] = {}
        self._actions: dict[str, QAction] = {}
        self._pending_joins: dict[str, list[str]] = {}
        self.urls: list[tuple] = []
        self.monitor_status: dict[tuple[str, str], tuple[bool, datetime]] = {}
        self.dcc_infos: dict[int, object] = {}
        self._tool_windows: dict[str, QWidget] = {}
        self.colors = apply_theme(app, self.prefs.theme, self.prefs.accent_color, self.prefs.ui_font_size,
                                  self.prefs.compact_mode)
        self.icon = QIcon()
        for size in (16, 24, 32, 48, 64, 128, 256, 512):
            self.icon.addFile(str(resource_path("icon.png")), QSize(size, size))
        self.setWindowIcon(self.icon)
        self.setWindowTitle(APP_NAME)
        self.resize(1180, 760)
        self._build_ui()
        self._build_menus()
        self._build_tray()
        self.spell = None
        self._spell_langs: tuple = ()
        self.spell_ready.connect(self.input.rehighlight)
        self.input.known_words = self._known_words
        self._init_features()
        self.apply_preferences(first=True)
        self._restore_window()

    # ================================================================ UI
    def _build_ui(self) -> None:
        # header bar
        header = QToolBar("Barra superior")
        header.setObjectName("header")
        header.setMovable(False)
        header.setFloatable(False)
        self.addToolBar(Qt.TopToolBarArea, header)
        self.logo_label = QLabel()
        self.logo_label.setAccessibleName(_("xIRC"))
        self.logo_label.setToolTip(f"xIRC v{__version__}")
        self.net_label = QLabel(_("Sin conexión"))
        self.net_label.setObjectName("netLabel")
        self.state_pill = QLabel(_(STATE_TEXT[ConnState.DISCONNECTED]))
        self.state_pill.setObjectName("statePill")
        self.tls_label = QLabel("")
        self.tls_label.setObjectName("muted")
        header.addWidget(self.logo_label)
        gap = QWidget()
        gap.setFixedWidth(10)
        header.addWidget(gap)
        # toolbar widgets are shown and hidden through their actions
        self._net_actions = [header.addWidget(self.net_label), header.addWidget(self.state_pill),
                             header.addWidget(self.tls_label)]
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        header.addWidget(spacer)
        self.header_buttons: dict[str, QToolButton] = {}
        self._header_icons = {"home": "home", "network_list": "networks", "join_channel": "plus",
                              "channel_list": "channels", "toggle_networks": "panel_left", "toggle_topic": "topic",
                              "toggle_userlist": "users", "preferences": "settings"}
        # the main actions say what they do; showing or hiding the side panels stays icon-only
        for aid, text, checkable, labeled in (
                ("home", _("Inicio"), False, False),
                ("network_list", _("Redes"), False, True),
                ("join_channel", _("Entrar en un canal"), False, True),
                ("toggle_networks", _("Mostrar/ocultar el panel de redes"), True, False),
                ("toggle_topic", _("Mostrar/ocultar el tema del canal"), True, False),
                ("toggle_userlist", _("Mostrar/ocultar la lista de usuarios"), True, False),
                ("preferences", _("Preferencias"), False, True)):
            b = QToolButton()
            b.setObjectName("headerButton")
            b.setText(text)
            b.setToolTip(text)
            b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon if labeled else Qt.ToolButtonIconOnly)
            b.setProperty("labeled", labeled)
            b.setIconSize(ICON_SIZE)
            b.setCheckable(checkable)
            b.setAccessibleName(text)
            b.clicked.connect(lambda _u=False, a=aid: self._trigger(a))
            header.addWidget(b)
            self.header_buttons[aid] = b
        self.logo_label.setCursor(Qt.PointingHandCursor)
        self.logo_label.setToolTip(_("Inicio") + f" · xIRC v{__version__}")
        self.logo_label.installEventFilter(self)

        # panels
        self.tree = NetworkTree()
        self.tree.is_xbnc = lambda nid: getattr(self.manager.config.network(nid), "kind", "") == "xbnc"
        self.tree.folded = set(self.manager.prefs.folded_networks)
        self.tree.folding_changed.connect(self._remember_folding)
        self.tree.colors = self.colors
        self.tree.buffer_selected.connect(self.select_buffer)
        self.tree.context_requested.connect(self._tree_menu)
        self.userlist = UserList()
        self.userlist.colors = self.colors
        self.userlist.user_activated.connect(self._open_query_from_list)
        self.userlist.context_requested.connect(self._user_menu)

        self.chan_title = QLabel("")
        self.chan_title.setObjectName("chanTitle")
        self.chan_title.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.topic = QLineEdit()
        self.topic.setObjectName("topic")
        self.topic.setPlaceholderText(_("Sin tema"))
        self.topic.setAccessibleName(_("Tema del canal"))
        self.topic.returnPressed.connect(self._topic_edited)
        self.chat = ChatView()
        self.chat.anchorClicked.connect(self._link_clicked)
        self.chat.top_reached.connect(self._load_older)
        self.chat.bottom_reached.connect(self._collapse_history)
        self.chat.setContextMenuPolicy(Qt.CustomContextMenu)
        self.chat.customContextMenuRequested.connect(self._chat_context)
        self.chat.text_dropped.connect(lambda t: (self.input.insert(t), self.input.setFocus()))
        self.chat.files_dropped.connect(self._files_dropped)

        # search bar
        self.search_bar = QWidget()
        sl = QHBoxLayout(self.search_bar)
        sl.setContentsMargins(0, 0, 0, 0)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText(_("Buscar en la conversación…"))
        self.search_edit.returnPressed.connect(lambda: self._find(False))
        self.search_case = QCheckBox(_("Mayúsc./minúsc."))
        prev_b = QPushButton(_("Anterior"))
        next_b = QPushButton(_("Siguiente"))
        close_b = QPushButton("✕")
        prev_b.clicked.connect(lambda: self._find(True))
        next_b.clicked.connect(lambda: self._find(False))
        close_b.clicked.connect(lambda: (self.search_bar.hide(), self.input.setFocus()))
        self.search_status = QLabel("")
        self.search_status.setObjectName("muted")
        for wdg in (self.search_edit, self.search_case, prev_b, next_b, self.search_status, close_b):
            sl.addWidget(wdg)
        self.search_bar.hide()

        # input row
        self.nick_button = QPushButton(_("nick"))
        self.nick_button.setObjectName("nickButton")
        self.nick_button.setToolTip(_("Cambiar nick"))
        self.nick_button.clicked.connect(self._change_nick)
        self.input = InputLine()
        self.input.submitted.connect(self._submit)
        self.input.multiline_paste.connect(self._multiline_paste)
        self.input.completion_source = self._completions
        self.input.setObjectName("input")
        self.composer = QWidget()
        self.composer.setObjectName("composer")
        self.composer.setAttribute(Qt.WA_StyledBackground, True)
        input_row = QHBoxLayout(self.composer)
        input_row.setContentsMargins(4, 2, 4, 2)
        input_row.setSpacing(2)
        input_row.addWidget(self.nick_button)
        input_row.addWidget(self.input, 1)
        self._build_input_extras(input_row)
        self.input.installEventFilter(self)

        chan_bar = QWidget()
        chan_bar.setObjectName("chanBar")
        chan_bar.setAttribute(Qt.WA_StyledBackground, True)
        cb = QHBoxLayout(chan_bar)
        cb.setContentsMargins(16, 8, 12, 8)
        cb.setSpacing(12)
        cb.addWidget(self.chan_title)
        cb.addWidget(self.topic, 1)
        self.chan_bar = chan_bar

        from .home import HintBar
        center = QWidget()
        center.setObjectName("chatPane")
        center.setAttribute(Qt.WA_StyledBackground, True)
        cl = QVBoxLayout(center)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setSpacing(0)
        cl.addWidget(chan_bar)
        body = QVBoxLayout()
        body.setContentsMargins(12, 6, 12, 12)
        body.setSpacing(8)
        body.addWidget(self.search_bar)
        body.addWidget(self.chat, 1)
        body.addWidget(self.reply_banner)
        self.hint_bar = HintBar()
        body.addWidget(self.hint_bar)
        body.addWidget(self.composer)
        cl.addLayout(body, 1)

        left = QWidget()
        left.setObjectName("sidebar")
        left.setAttribute(Qt.WA_StyledBackground, True)
        ll = QVBoxLayout(left)
        ll.setContentsMargins(2, 8, 2, 6)
        ll.addWidget(self.tree)
        right = QWidget()
        right.setObjectName("sidebar")
        right.setAttribute(Qt.WA_StyledBackground, True)
        rl = QVBoxLayout(right)
        rl.setContentsMargins(8, 8, 8, 6)
        rl.addWidget(self.userlist)
        self.left_panel, self.right_panel = left, right

        self.splitter = QSplitter(Qt.Horizontal)
        self.splitter.addWidget(left)
        from PySide6.QtWidgets import QStackedWidget
        from .home import HomePage
        self.home = HomePage()
        self.home.add_network.connect(lambda: self.show_wizard("irc"))
        self.home.add_xbnc.connect(lambda: self.show_wizard("xbnc"))
        self.home.join_channel.connect(self._join_dialog)
        self.home.import_other.connect(self.show_import_other)
        self.home.connect_network.connect(self.connect_network)
        self.home.open_network.connect(self._open_network)
        self.home.edit_network.connect(self._edit_network)
        self.center_stack = QStackedWidget()
        self.center_stack.addWidget(self.home)
        self.center_stack.addWidget(center)
        self.chat_page = center
        self.splitter.addWidget(self.center_stack)
        self.splitter.addWidget(right)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setSizes([220, 760, 200])
        self.splitter.setHandleWidth(1)
        self.splitter.setChildrenCollapsible(False)
        self.setCentralWidget(self.splitter)

        # status bar
        self.status_text = QLabel(_("Listo"))
        self.typing_label = QLabel("")
        self.typing_label.setObjectName("typing")
        self.lag_label = QLabel("")
        self.activity_label = QLabel("")
        self.activity_label.setTextFormat(Qt.RichText)
        self.activity_label.linkActivated.connect(lambda _link: self.show_mentions())   # "· 3 menciones"
        self.statusBar().addWidget(self.status_text, 1)
        self.statusBar().addWidget(self.typing_label)
        self.statusBar().addPermanentWidget(self.activity_label)
        self.statusBar().addPermanentWidget(self.lag_label)

        for i in range(1, 10):
            sc = QShortcut(QKeySequence(f"Alt+{i}"), self)
            sc.activated.connect(lambda n=i: self._select_index(n - 1))
        self.input.setFocus()

    def _build_menus(self) -> None:
        mb = self.menuBar()
        # six menus: xIRC, Conversación, Ver, Herramientas, xBNC and Ayuda
        m_file = mb.addMenu(_("&xIRC"))
        self._add_action(m_file, "home", self.show_home)
        a = m_file.addAction(_("Añadir una red…"))
        a.triggered.connect(lambda: self.show_wizard("irc"))
        self._add_action(m_file, "network_list", self.show_network_list)
        m_file.addSeparator()
        other = m_file.addAction(_("Importar de otro cliente IRC…"))
        other.triggered.connect(self.show_import_other)
        imp = m_file.addAction(_("Importar configuración…"))
        imp.triggered.connect(self._import_config)
        exp = m_file.addAction(_("Exportar configuración…"))
        exp.triggered.connect(self._export_config)
        m_file.addSeparator()
        self._add_action(m_file, "preferences", self.show_preferences)
        self._add_action(m_file, "quit", self.quit_app)

        m_conv = mb.addMenu(_("&Conversación"))
        self._add_action(m_conv, "join_channel", self._join_dialog)
        self._add_action(m_conv, "channel_list", self.show_channel_list)
        self.fav_menu = m_conv.addMenu(_("Favoritos"))
        self.fav_menu.aboutToShow.connect(self._fill_favorites)
        m_conv.addSeparator()
        a = m_conv.addAction(_("Conectar"))
        a.triggered.connect(lambda: self.current and self.connect_network(self.current[0]))
        a = m_conv.addAction(_("Reconectar"))
        a.triggered.connect(lambda: self.current and self.manager.reconnect(self.current[0]))
        a = m_conv.addAction(_("Desconectar"))
        a.triggered.connect(lambda: self.current and self.manager.disconnect(self.current[0]))
        a = m_conv.addAction(_("Marcar como ausente / volver"))
        a.triggered.connect(self._toggle_away)
        m_conv.addSeparator()
        self._add_action(m_conv, "prev_buffer", lambda: self._cycle(-1))
        self._add_action(m_conv, "next_buffer", lambda: self._cycle(1))
        self._add_action(m_conv, "next_unread", self._next_unread)
        self._add_action(m_conv, "focus_input", lambda: self.input.setFocus())
        m_conv.addSeparator()
        self._add_action(m_conv, "search", self.show_search)
        self._add_action(m_conv, "clear", self._clear_current)
        self._add_action(m_conv, "close_buffer", self._close_current)

        m_view = mb.addMenu(_("&Ver"))
        for aid in ("toggle_menubar", "toggle_networks", "toggle_topic", "toggle_userlist"):
            act = self._add_action(m_view, aid, lambda checked=False, a=aid: self._toggle_panel(a))
            act.setCheckable(True)
        m_view.addSeparator()
        self._add_action(m_view, "fold_networks", lambda: self.tree.set_all_folded(True))
        self._add_action(m_view, "unfold_networks", lambda: self.tree.set_all_folded(False))
        m_view.addSeparator()
        self.theme_menu = theme_menu = m_view.addMenu(_("Tema de colores"))
        theme_menu.aboutToShow.connect(self._fill_theme_menu)
        self._fill_theme_menu()
        self._add_action(m_view, "themes", self.show_themes)

        m_tools = mb.addMenu(_("&Herramientas"))
        self._add_action(m_tools, "palette", self.show_palette)
        self._add_action(m_tools, "history_search", lambda: self.show_history_search())
        self._add_action(m_tools, "mentions", self.show_mentions)
        m_tools.addSeparator()
        self._add_action(m_tools, "dcc_window", lambda: self.show_tool("dcc"))
        self._add_action(m_tools, "url_grabber", lambda: self.show_tool("urls"))
        self._add_action(m_tools, "notify_list", lambda: self.show_tool("notify"))
        self._add_action(m_tools, "channel_ops", self.show_channel_ops)
        self._add_action(m_tools, "detach", self.detach_current)
        m_tools.addSeparator()
        self._add_action(m_tools, "script_editor", self.show_script_editor)
        self._add_action(m_tools, "plugins", lambda: self.show_tool("plugins"))
        m_tools.addSeparator()
        self._add_action(m_tools, "lock", self.lock_now)
        a = m_tools.addAction(_("Buscar actualizaciones…"))
        a.triggered.connect(lambda: (self.check_updates(False), self.check_plugin_updates(False)))   # xIRC and plugins

        m_bnc = mb.addMenu(_("x&BNC"))
        self._add_action(m_bnc, "xbnc_accounts", self.show_xbnc_accounts)
        m_bnc.addSeparator()
        for label, cmd in ((_("Estado de la conexión"), "status"), (_("Mis redes"), "networks"),
                           (_("Clientes conectados"), "clients"), (_("Ayuda de *status"), "help")):
            a = m_bnc.addAction(label)
            a.triggered.connect(lambda _u=False, c=cmd: self._xbnc_status(c))
        a = m_bnc.addAction(_("Añadir una red…"))
        a.triggered.connect(self._xbnc_add_network)
        a = m_bnc.addAction(_("Recuperar historial de esta ventana…"))
        a.triggered.connect(self._xbnc_playbuffer)
        m_bnc.addSeparator()
        a = m_bnc.addAction(_("Abrir el panel web"))
        a.triggered.connect(self._xbnc_panel)
        a = m_bnc.addAction(_("Wiki de xBNC"))
        a.triggered.connect(lambda: QDesktopServices.openUrl(QUrl(XBNC_WEBSITE + "/wiki/")))

        m_help = mb.addMenu(_("A&yuda"))
        a = m_help.addAction(_("Comandos"))
        a.triggered.connect(lambda: self._run_in_current("/help"))
        a = m_help.addAction(_("Abrir carpeta de registros"))
        a.triggered.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.paths.logs))))
        a = m_help.addAction(_("Wiki de xIRC"))
        a.triggered.connect(lambda: QDesktopServices.openUrl(QUrl(website_url("wiki/"))))
        a = m_help.addAction(_("Sitio web de xIRC"))
        a.triggered.connect(lambda: QDesktopServices.openUrl(QUrl(website_url())))
        a = m_help.addAction(_("Sitio de xBNC"))
        a.triggered.connect(lambda: QDesktopServices.openUrl(QUrl(XBNC_WEBSITE)))
        a = m_help.addAction(_("Novedades de esta versión"))
        a.triggered.connect(self.show_whats_new)
        a = m_help.addAction(_("Informar de un problema…"))
        a.triggered.connect(self.show_report_problem)
        a = m_help.addAction(_("Acerca de xIRC"))
        a.triggered.connect(self._about)

    def _add_action(self, menu: QMenu, aid: str, slot) -> QAction:
        from .actions import ACTIONS_BY_ID
        act = QAction(ACTIONS_BY_ID[aid].label, self)
        act.triggered.connect(slot)
        act.setShortcutContext(Qt.ApplicationShortcut)
        menu.addAction(act)
        self.addAction(act)  # shortcuts keep working with the menu bar hidden
        self._actions[aid] = act
        return act

    def _trigger(self, aid: str) -> None:
        if aid.startswith("toggle_"):
            self._toggle_panel(aid)
            return
        act = self._actions.get(aid)
        if act:
            act.trigger()

    def _build_tray(self) -> None:
        self.tray = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray = QSystemTrayIcon(tray_icon(self.prefs.tray_icon_style), self)
        self.tray.setToolTip(APP_NAME)
        menu = QMenu()
        menu.addAction(_("Mostrar / ocultar"), self._toggle_visible)
        menu.addAction(_("Salir"), self.quit_app)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda reason: self._toggle_visible()
                                    if reason == QSystemTrayIcon.Trigger else None)

    # ======================================================== preferences
    def chat_font(self) -> QFont:
        if self.prefs.font_family:
            f = QFont(self.prefs.font_family)
        elif self.prefs.chat_monospace:
            f = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        else:
            f = QFontDatabase.systemFont(QFontDatabase.GeneralFont)
        f.setPointSize(self.prefs.font_size)
        return f

    def apply_preferences(self, first: bool = False) -> None:
        p = self.prefs
        # the system's fixed-width font draws ASCII art, MOTDs and tables as their authors drew them
        render.MONO_FAMILY = QFontDatabase.systemFont(QFontDatabase.FixedFont).family() or "monospace"
        self.colors = apply_theme(self.app, p.theme, p.accent_color, p.ui_font_size, p.compact_mode)
        self._avatar_cache = {} if hasattr(self, "_avatar_cache") else None
        logo = QPixmap(str(logo_path(self.colors)))
        ratio = self.devicePixelRatioF() or 1.0
        logo = logo.scaledToHeight(int((20 if p.compact_mode else 24) * ratio), Qt.SmoothTransformation)
        logo.setDevicePixelRatio(ratio)
        self.logo_label.setPixmap(logo)
        self.tree.colors = self.colors
        self.tree.compact = p.compact_mode
        if hasattr(self, "upload_button"):
            self.upload_button.setVisible(bool(self.current and self._upload_targets(self.current[0])))
        self.tree.doItemsLayout()
        self.userlist.colors = self.colors
        self.userlist.compact = p.compact_mode
        self._refresh_icons()
        self.userlist.prefix_colors = p.prefix_colors
        self.input.completion_suffix = p.tab_completion_suffix
        font = self.chat_font()
        self.chat.setFont(font)
        for aid, act in self._actions.items():
            act.setShortcut(QKeySequence(shortcut_for(aid, p.shortcuts)))
        self._set_panel("toggle_networks", p.show_networks)
        self._set_panel("toggle_userlist", p.show_userlist)
        self._set_panel("toggle_topic", p.show_topic)
        self._set_panel("toggle_menubar", p.show_menubar)
        if self.tray:
            self.tray.setVisible(p.tray_icon)
            self.tray.setIcon(tray_icon(p.tray_icon_style))
        self._setup_spell()
        if not first:
            for k, buf in self.buffers.items():
                buf.document.setDefaultFont(font)
                buf.document.setMaximumBlockCount(max(200, p.max_scrollback))
                if k == self.current:
                    self._rerender_all(buf)
                else:
                    buf.stale = True         # re-rendered when the window is opened (keeps this instant)
                self.tree.refresh(buf, self._is_favorite(buf))
            if self.current:
                self._show_users(self.buffers.get(self.current))
            self._update_header()

    def _refresh_icons(self) -> None:
        c = self.colors
        for aid, b in self.header_buttons.items():
            b.setIcon(icons.icon(self._header_icons[aid], c.muted, c.accent if b.isCheckable() else c.text))
        for b, name in ((self.emoji_button, "emoji"), (self.color_button, "format"), (self.upload_button, "attach")):
            b.setIcon(icons.icon(name, c.muted, c.text))
            b.setIconSize(ICON_SIZE)
            b.setText("")

    def eventFilter(self, obj, event) -> bool:
        if obj is getattr(self, "logo_label", None) and event.type() == QEvent.MouseButtonRelease:
            self.show_home()
            return True
        if obj is self.input and event.type() in (QEvent.FocusIn, QEvent.FocusOut):
            self.composer.setProperty("focused", event.type() == QEvent.FocusIn)
            self.composer.style().unpolish(self.composer)
            self.composer.style().polish(self.composer)
        return super().eventFilter(obj, event)

    def _set_theme(self, theme: str) -> None:
        self.prefs.theme = theme
        self.manager.apply_preferences()
        self.apply_preferences()

    def _set_panel(self, aid: str, visible: bool) -> None:
        widget = {"toggle_networks": self.left_panel, "toggle_userlist": self.right_panel,
                  "toggle_topic": self.topic, "toggle_menubar": self.menuBar()}[aid]
        if aid == "toggle_userlist":
            buf = self.buffers.get(self.current) if self.current else None
            widget.setVisible(visible and (buf is None or buf.is_channel))
        else:
            widget.setVisible(visible)
        act = self._actions.get(aid)
        if act:
            act.setChecked(visible)
        b = self.header_buttons.get(aid)
        if b:
            b.setChecked(visible)

    def _toggle_panel(self, aid: str) -> None:
        attr = {"toggle_networks": "show_networks", "toggle_userlist": "show_userlist",
                "toggle_topic": "show_topic", "toggle_menubar": "show_menubar"}[aid]
        setattr(self.prefs, attr, not getattr(self.prefs, attr))
        self._set_panel(aid, getattr(self.prefs, attr))
        self.manager.save_config()

    # ============================================================ events
    def on_event(self, e: ev.Event) -> None:
        nid = getattr(e, "network_id", None)
        if nid in self._closed_networks:
            # The network was closed: its last messages (the disconnection) must not open it again.
            # A new connection to it (from the network list, /server, Reconnect…) opens it as usual.
            if not (isinstance(e, ev.ConnectionStateChanged) and e.state == ConnState.CONNECTING):
                return
            self._closed_networks.discard(nid)
        try:
            handler = getattr(self, "_ev_" + type(e).__name__, None)
            if handler:
                handler(e)
        except Exception:
            log.exception("Error procesando evento %s", type(e).__name__)

    def _ev_ConnectionStateChanged(self, e: ev.ConnectionStateChanged) -> None:
        st = self.net_state.setdefault(e.network_id, {})
        st.update(state=e.state, detail=e.detail, secure=e.secure if e.state != ConnState.DISCONNECTED else False)
        if e.state == ConnState.DISCONNECTED or (e.secure and e.fingerprint):
            st["fingerprint"] = e.fingerprint if e.state != ConnState.DISCONNECTED else ""
        if e.server:
            st["server"] = e.server
        self._ensure_buffer(e.network_id, SERVER)
        self.tree.set_network_state(e.network_id, self.manager.network_name(e.network_id), e.state, e.detail)
        if e.state == ConnState.CONNECTED:
            self._ev_ConnectedExtras(e.network_id)
            for cmd in self._pending_joins.pop(e.network_id, []):
                self.manager.execute(e.network_id, SERVER, cmd)
            for (nid, key), b in self.buffers.items():
                if nid == e.network_id and b.kind == BufferKind.QUERY:
                    b.joined = True
        if e.state == ConnState.DISCONNECTED or e.state == ConnState.RECONNECTING:
            for (nid, key), b in self.buffers.items():
                if nid == e.network_id and b.kind == BufferKind.CHANNEL:
                    b.joined = False
                    b.users = ()
                    self.tree.refresh(b, self._is_favorite(b))
        self._update_header()
        if self.current and self.current[0] == e.network_id:
            self._show_users(self.buffers.get(self.current))

    def _ev_NetworkInfoChanged(self, e: ev.NetworkInfoChanged) -> None:
        st = self.net_state.setdefault(e.network_id, {})
        st.update(nick=e.nick, network_name=e.network_name, lag=e.lag_ms, umodes=e.user_modes, away=e.away)
        self._update_header()

    def _ev_BufferOpened(self, e: ev.BufferOpened) -> None:
        buf = self._ensure_buffer(e.network_id, e.key, e.buffer, e.kind, live_from=e.since)
        if e.kind == BufferKind.CHANNEL:
            buf.joined = True
            buf.name = e.buffer
            self.tree.refresh(buf, self._is_favorite(buf))
        if e.focus or self.current is None:
            self.select_buffer(e.network_id, e.key)

    def _ev_BufferClosed(self, e: ev.BufferClosed) -> None:
        self._remove_buffer(e.network_id, e.key)

    def _ev_BufferRenamed(self, e: ev.BufferRenamed) -> None:
        buf = self.buffers.pop((e.network_id, e.old_key), None)
        if buf is None:
            return
        if (e.network_id, e.new_key) in self.buffers:  # merge into existing
            self.buffers[(e.network_id, e.old_key)] = buf
            self._remove_buffer(e.network_id, e.old_key)
            return
        buf.key, buf.name = e.new_key, e.new_name
        self.buffers[(e.network_id, e.new_key)] = buf
        self.tree.rekey(e.network_id, e.old_key, e.new_key)
        self.tree.refresh(buf, False)
        if self.current == (e.network_id, e.old_key):
            self.current = (e.network_id, e.new_key)
            self._update_header()

    def _ev_ChatLine(self, e: ev.ChatLine) -> None:
        window = e.key
        if window == ACTIVE:
            window = self.current[1] if self.current and self.current[0] == e.network_id else SERVER
        since = None if e.history else e.time
        buf = self.buffers.get((e.network_id, window)) or self._ensure_buffer(e.network_id, window, live_from=since)
        buf.records.append(e)
        if self.prefs.url_grabber and not e.history and e.kind in MESSAGE_KINDS | {"topic"}:
            self._grab_urls(e, buf)
        if e.nick and e.kind in MESSAGE_KINDS:
            buf.note_speaker(e.nick)
        if not self._visible_line(buf, e):
            return
        is_current = self.current == (e.network_id, window)
        follow = is_current and self.chat.at_bottom() and self.prefs.autoscroll
        self._append_line(buf, e)
        if follow:
            self.chat.scroll_to_bottom()
        if is_current and self.isActiveWindow() and not e.history:
            self._mark_current_read()
        focused = is_current and self.isActiveWindow()
        if not is_current and not e.self_msg and not e.history:
            level = ACTIVITY_EVENT
            if e.kind in MESSAGE_KINDS and e.nick:
                level = ACTIVITY_MESSAGE
                buf.unread += 1
            if e.highlight or (buf.kind in (BufferKind.QUERY, BufferKind.DCC_CHAT) and e.kind in MESSAGE_KINDS and e.nick):
                level = ACTIVITY_HIGHLIGHT
            if level > buf.activity:
                buf.activity = level
            self.tree.refresh(buf, self._is_favorite(buf))
            self._update_activity_label()
        if not e.self_msg and not e.history and e.kind in MESSAGE_KINDS and e.nick:
            self._maybe_notify(buf, e, focused)
            if e.highlight or buf.kind == BufferKind.QUERY:
                self.announce(_('{nick} en {name}: {x}').format(nick=e.nick, name=buf.name, x=formatting.strip(e.text)[:120]))

    def _ev_UserListChanged(self, e: ev.UserListChanged) -> None:
        buf = self.buffers.get((e.network_id, e.key))
        if buf is None:
            return
        buf.users = e.users
        if self.current == (e.network_id, e.key):
            self._show_users(buf)
            self._update_header()                 # the status bar counts the users too

    def _ev_TopicChanged(self, e: ev.TopicChanged) -> None:
        buf = self.buffers.get((e.network_id, e.key))
        if buf is None:
            return
        buf.topic = e.topic
        self.tree.refresh(buf, self._is_favorite(buf))
        if self.current == (e.network_id, e.key):
            self._update_header()

    def _ev_ChannelModesChanged(self, e: ev.ChannelModesChanged) -> None:
        buf = self.buffers.get((e.network_id, e.key))
        if buf:
            buf.modes = e.modes
            if self.current == (e.network_id, e.key):
                self._update_header()

    def _ev_ChannelListBatch(self, e: ev.ChannelListBatch) -> None:
        dlg = self.channel_list_dialogs.get(e.network_id)
        if dlg is None:
            dlg = self._open_channel_list(e.network_id, request=False)
        dlg.add_batch(e)

    def _ev_UiAction(self, e: ev.UiAction) -> None:
        key = e.key if e.key != ACTIVE else (self.current[1] if self.current else SERVER)
        if e.action == "clear":
            buf = self.buffers.get((e.network_id, key))
            if buf:
                buf.records.clear()
                buf.clear()
        elif e.action == "close":
            self.close_buffer(e.network_id, key)
        elif e.action == "network_removed":
            self.network_removed(e.network_id)
        elif e.action == "network_renamed":
            self.network_renamed(e.network_id)
        elif e.action == "script_editor":
            self.show_script_editor()
        elif e.action == "scripts_reloaded":
            n = int(e.arg or 0)
            self.status_text.setText(_("Scripts aplicados") + (_(' con {n} errores').format(n=n) if n else _(" correctamente")))
        elif e.action == "plugins_changed":
            w = self._tool_windows.get("plugins")
            if w is not None:
                w.refresh()
        elif e.action == "channel_list":
            dlg = self._open_channel_list(e.network_id, request=False)
            dlg.reset()

    def _ev_CoreError(self, e: ev.CoreError) -> None:
        self.status_text.setText(e.message)

    def _ev_MonitorStatus(self, e: ev.MonitorStatus) -> None:
        self.monitor_status[(e.network_id, e.nick.lower())] = (e.online, datetime.now())
        w = self._tool_windows.get("notify")
        if w is not None and w.isVisible():
            w.refresh()
        if e.online and self.tray and self.tray.isVisible() and self.prefs.notify_private:
            self.tray.showMessage(APP_NAME, _('{nick} se ha conectado ({x})').format(nick=e.nick, x=self.manager.network_name(e.network_id)),
                                  self.icon, 4000)

    def _ev_InviteReceived(self, e: ev.InviteReceived) -> None:
        if self.tray and self.tray.isVisible() and not self.isActiveWindow():
            self.tray.showMessage(APP_NAME, _('{by} te invita a {channel}').format(by=e.by, channel=e.channel), self.icon, 5000)

    # ============================================================ buffers
    def _ensure_buffer(self, nid: str, key: str, name: str | None = None,
                       kind: BufferKind | None = None, live_from: datetime | None = None) -> Buffer:
        buf = self.buffers.get((nid, key))
        if buf is not None:
            return buf
        if kind is None:
            if key == SERVER:
                kind = BufferKind.SERVER
            elif key.startswith("="):
                kind = BufferKind.DCC_CHAT
            else:
                kind = BufferKind.CHANNEL if key[:1] in "#&!+" else BufferKind.QUERY
        if name is None:
            name = self.manager.network_name(nid) if key == SERVER else self.manager.buffer_name(nid, key)
        doc = new_document(self, self.chat_font(), self.prefs.max_scrollback)
        buf = Buffer(nid, key, name if key != SERVER else self.manager.network_name(nid), kind, doc)
        buf.records = deque(maxlen=max(200, self.prefs.max_scrollback))
        self.buffers[(nid, key)] = buf
        if key == SERVER:
            self.tree.network_item(nid, self.manager.network_name(nid))
        else:
            self._ensure_buffer(nid, SERVER)
            self.tree.add_buffer(buf, self.manager.network_name(nid), self._is_favorite(buf))
            if kind != BufferKind.DCC_CHAT:
                self._load_log(buf, live_from)
        return buf

    def _load_log(self, buf: Buffer, live_from: datetime | None = None) -> None:
        """The last lines of the local history. *live_from*: the time of the event that opened the window; that
        event and the ones after it are already in the history but arrive live, so they are not loaded twice."""
        n = self.prefs.load_scrollback_lines
        if n <= 0:
            return
        h = self.manager.history
        entries = h.before(buf.network_id, buf.key, live_from, n) if live_from else h.tail(buf.network_id, buf.key, n)
        for m in entries:
            line = ev.ChatLine(buf.network_id, buf.key, m.kind, m.text, m.time, nick=m.nick, history=True,
                               self_msg=m.self_msg, msgid=m.msgid)
            buf.records.append(line)
            if self._visible_line(buf, line):
                self._append_line(buf, line, live=False)
        if entries:
            sep = ev.ChatLine(buf.network_id, buf.key, "info", _("— fin del registro anterior —"),
                              datetime.now(timezone.utc))
            buf.records.append(sep)
            self._append_line(buf, sep, live=False)

    def _remove_buffer(self, nid: str, key: str) -> None:
        order = self.tree.ordered()
        buf = self.buffers.pop((nid, key), None)
        if buf is not None:
            buf.document.deleteLater()
        self.tree.remove(nid, key)
        if self.current == (nid, key):
            self.current = None
            idx = order.index((nid, key)) if (nid, key) in order else 0
            remaining = [k for k in order if k in self.buffers]
            if remaining:
                nxt = remaining[min(max(0, idx - 1), len(remaining) - 1)]
                self.select_buffer(*nxt)
            else:
                self.show_home()

    def select_buffer(self, nid: str, key: str) -> None:
        buf = self.buffers.get((nid, key))
        if buf is None:
            return
        prev = self.buffers.get(self.current) if self.current else None
        if prev is not None and prev is not buf:
            prev.marker_pending = True
            if self.reply_to:
                self._cancel_reply()
        self.current = (nid, key)
        self.center_stack.setCurrentWidget(self.chat_page)
        if buf.stale:
            buf.stale = False
            self._rerender_all(buf)
        self.chat.setDocument(buf.document)
        self.chat.setFont(self.chat_font())
        self.chat.scroll_to_bottom()
        buf.unread = 0
        buf.activity = ACTIVITY_NONE
        self.tree.select(nid, key)
        self.tree.refresh(buf, self._is_favorite(buf))
        self._show_users(buf)
        self._update_header()
        self._update_activity_label()
        self._mark_current_read()
        self._refresh_typing()
        self.upload_button.setVisible(bool(self._upload_targets(nid)) and buf.kind in (BufferKind.CHANNEL, BufferKind.QUERY))

    def close_buffer(self, nid: str, key: str) -> None:
        if key == SERVER:
            st = self.net_state.get(nid, {}).get("state", ConnState.DISCONNECTED)
            if st != ConnState.DISCONNECTED:
                if QMessageBox.question(self, APP_NAME, _('¿Desconectar de {x} y cerrar sus ventanas?').format(x=self.manager.network_name(nid))) != QMessageBox.Yes:
                    return
                self._closed_networks.add(nid)
                self.manager.disconnect(nid)
            for k in [k for k in list(self.buffers) if k[0] == nid and k[1] != SERVER]:
                self._remove_buffer(*k)
            self._remove_buffer(nid, SERVER)
            return
        self.manager.close_buffer(nid, key)

    # ============================================================ render
    def _render(self, e: ev.ChatLine) -> str:
        return render_line(kind=e.kind, text=e.text, nick=e.nick, prefix=e.prefix, time=e.time,
                           self_msg=e.self_msg, highlight=e.highlight, history=e.history, prefs=self.prefs,
                           colors=self.colors)

    def _visible_line(self, buf: Buffer, e: ev.ChatLine) -> bool:
        if e.kind in JOINPART:
            cp = self._channel_prefs(buf, create=False)
            hide = cp.hide_joinpart if cp and cp.hide_joinpart is not None else self.prefs.hide_joinpart
            if hide:
                return False
        return True

    def _rerender(self, buf: Buffer) -> None:
        self._rerender_all(buf)

    # ======================================================= header/info
    def _update_header(self) -> None:
        self._update_hint()
        self._refresh_home()
        for act in self._net_actions:
            act.setVisible(bool(self.current))      # the start page has no network to describe
        if not self.current:
            self.net_label.setText(_("Sin conexión"))
            self._set_pill(ConnState.DISCONNECTED)
            self.topic.setText("")
            self.chan_title.setText("")
            self.setWindowTitle(APP_NAME)
            return
        nid, key = self.current
        st = self.net_state.get(nid, {})
        state = st.get("state", ConnState.DISCONNECTED)
        buf = self.buffers.get(self.current)
        net_display = st.get("network_name") or self.manager.network_name(nid)
        self.net_label.setText(net_display)          # the server is in the channel bar and the tooltip
        self.net_label.setToolTip(st.get("server", ""))
        self._set_pill(state)
        self.tls_label.setText("🔒 TLS" if st.get("secure") else (_("⚠ sin cifrar") if state == ConnState.CONNECTED else ""))
        fp = st.get("fingerprint", "") if st.get("secure") else ""
        self.tls_label.setToolTip(_("Conexión cifrada con TLS.\nHuella SHA-256 del certificado: {fingerprint}")
                                  .format(fingerprint=fp) if fp else "")
        nick = st.get("nick") or (self.manager.config.network(nid).nick if self.manager.config.network(nid) else "")
        self.nick_button.setText(nick + (_(" (ausente)") if st.get("away") else ""))
        lag = st.get("lag")
        self.lag_label.setText(f"lag {lag} ms" if lag is not None else "")
        if buf:
            fk = (self.manager.fish.get(nid, buf.name)
                  if buf.kind in (BufferKind.CHANNEL, BufferKind.QUERY) else None)
            self.chan_title.setText(net_display if buf.kind == BufferKind.SERVER else ("🔒 " if fk else "") + buf.name)
            self.chan_title.setToolTip(_("Conversación cifrada con FiSH ({mode})").format(mode=fk[1].upper()) if fk else "")
            if buf.kind == BufferKind.CHANNEL:
                self.topic.setText(formatting.strip(buf.topic))
                self.topic.setReadOnly(False)
                self.topic.setToolTip(buf.topic)
                modes = f" [{buf.modes}]" if buf.modes else ""
                self.setWindowTitle(f"{buf.name}{modes} — {net_display} — {APP_NAME}")
                n = len(buf.users)
                self.status_text.setText(f"{buf.name}{modes} · " + (_("{n} usuario") if n == 1 else
                                                                     _("{n} usuarios")).format(n=n))
            elif buf.kind == BufferKind.DCC_CHAT:
                self.topic.setText(_('Chat directo (DCC) con {x} — no pasa por el servidor IRC').format(x=buf.name[1:]))
                self.topic.setReadOnly(True)
                self.setWindowTitle(f"{buf.name} — {APP_NAME}")
            elif buf.kind == BufferKind.QUERY:
                self.topic.setText(_('Conversación privada con {name}').format(name=buf.name))
                self.topic.setReadOnly(True)
                self.setWindowTitle(f"{buf.name} — {net_display} — {APP_NAME}")
                self.status_text.setText(st.get("detail", ""))
            else:
                self.topic.setText(st.get("detail", ""))
                self.topic.setReadOnly(True)
                self.setWindowTitle(f"{net_display} — {APP_NAME}")
                self.status_text.setText(st.get("detail", ""))

    def _set_pill(self, state: ConnState) -> None:
        self.state_pill.setText(_(STATE_TEXT[state]) if state in STATE_TEXT else "")
        col = QColor(STATE_COLORS.get(state, "#7c8799"))
        bg = QColor(col)
        bg.setAlphaF(0.16)
        self.state_pill.setStyleSheet(f"background: rgba({bg.red()},{bg.green()},{bg.blue()},{bg.alphaF():.2f});"
                                      f"color: {col.name()};")

    def _update_activity_label(self) -> None:
        n = sum(1 for b in self.buffers.values() if b.activity >= ACTIVITY_MESSAGE)
        h = sum(1 for b in self.buffers.values() if b.activity == ACTIVITY_HIGHLIGHT)
        import html as _html
        c = self.colors
        mentions = (f' · <a href="mentions" style="color:{c.accent};text-decoration:none">'
                    + _html.escape(_('{h} menciones').format(h=h)) + "</a>") if h else ""
        self.activity_label.setText(_html.escape(_('{n} con mensajes nuevos').format(n=n) if n else "") + mentions)
        self.activity_label.setToolTip(_("Pulsa en las menciones para verlas todas") if h else "")

    def _show_users(self, buf: Buffer | None) -> None:
        is_chan = bool(buf and buf.is_channel)
        self.right_panel.setVisible(is_chan and self.prefs.show_userlist)
        self.userlist.set_users(buf.users if is_chan else ())

    # ======================================================= notifications
    def _maybe_notify(self, buf: Buffer, e: ev.ChatLine, focused: bool) -> None:
        p = self.prefs
        cp = self._channel_prefs(buf, create=False)
        if cp and cp.mute:
            return
        private = buf.kind in (BufferKind.QUERY, BufferKind.DCC_CHAT)
        if not ((e.highlight and p.notify_highlight) or (private and p.notify_private)
                or (e.highlight and p.sound_highlight) or (private and p.sound_private)):
            return
        if p.notify_only_unfocused and focused:
            return
        text = formatting.strip(e.text)
        title = f"{e.nick} en {buf.name}" if buf.is_channel else _('Mensaje de {nick}').format(nick=e.nick)
        if ((e.highlight and p.notify_highlight) or (private and p.notify_private)):
            if self.tray and self.tray.isVisible():
                self.tray.showMessage(title, text[:200], self.icon, 6000)
            QApplication.alert(self, 0)
        if (e.highlight and p.sound_highlight) or (private and p.sound_private):
            QApplication.beep()

    # =========================================================== input
    def _submit(self, text: str) -> None:
        if not self.current:
            self.status_text.setText(_("Abre una red primero (Ctrl+S)"))
            return
        nid, key = self.current
        if self.prefs.emoji_completion and not text.startswith("/"):
            text = replace_shortcodes(text)
        self._last_typing_text = ""
        if self.reply_to and not text.startswith("/"):
            buf = self.buffers.get(self.current)
            msgid = self.reply_to[0]
            self._cancel_reply()
            if buf is not None and buf.kind in (BufferKind.CHANNEL, BufferKind.QUERY):
                self.manager.session_call(nid, "say", buf.name, text, origin=key, reply_to=msgid)
                return
        self.manager.execute(nid, key, text)

    def _run_in_current(self, text: str) -> None:
        if self.current:
            self.manager.execute(self.current[0], self.current[1], text)
        elif self.manager.config.networks:
            self.manager.execute(self.manager.config.networks[0].id, SERVER, text)

    def _multiline_paste(self, text: str) -> None:
        lines = [l for l in text.split("\n") if l.strip()]
        if not lines or not self.current:
            return
        if self.prefs.confirm_multiline_paste and len(lines) > 1:
            box = QMessageBox(QMessageBox.Question, APP_NAME,
                              _('Vas a enviar {n_lines} líneas a {name}. ¿Continuar?').format(n_lines=len(lines), name=self.buffers[self.current].name),
                              QMessageBox.Yes | QMessageBox.No, self)
            if box.exec() != QMessageBox.Yes:
                self.input.setText(" ".join(lines))
                return
        for l in lines:
            self._submit("/" + l if l.startswith("/") else l)

    def _completions(self, word: str, at_start: bool, is_command: bool) -> list[str]:
        if is_command:
            names = sorted(set(COMMANDS) | set(self.manager.config.aliases) | set(self.manager.plugins.commands))
            w = word[1:].lower()
            return ["/" + n for n in names if n.startswith(w)]
        emo = self._emoji_completions(word)
        if emo:
            return emo
        buf = self.buffers.get(self.current) if self.current else None
        if word[:1] in "#&":
            chans = sorted({b.name for (nid, _u), b in self.buffers.items()
                            if b.is_channel and self.current and nid == self.current[0]})
            return [c for c in chans if c.lower().startswith(word.lower())]
        if buf is None:
            return []
        wl = word.lower()
        nicks = [u.nick for u in buf.users] if buf.is_channel else [buf.name]
        if buf.kind == BufferKind.QUERY:
            nicks.append(self.net_state.get(buf.network_id, {}).get("nick", ""))
        matches = [n for n in nicks if n and n.lower().startswith(wl)]
        matches.sort(key=lambda n: (-buf.last_spoke.get(n.lower(), 0), n.lower()))
        return matches

    def _change_nick(self) -> None:
        if not self.current:
            return
        cur = self.net_state.get(self.current[0], {}).get("nick", "")
        nick, ok = QInputDialog.getText(self, APP_NAME, _("Nuevo nick:"), text=cur)
        if ok and nick.strip():
            self.manager.execute(self.current[0], self.current[1], f"/nick {nick.strip()}")

    def _topic_edited(self) -> None:
        buf = self.buffers.get(self.current) if self.current else None
        if buf and buf.is_channel:
            new = self.topic.text()
            if new != formatting.strip(buf.topic):
                self.manager.execute(buf.network_id, buf.key, f"/topic {buf.name} {new}")
            self.input.setFocus()

    def _link_clicked(self, url: QUrl) -> None:
        s = url.toString()
        if s.startswith("xnick:"):
            nick = unquote(s[6:])
            self.input.insert(nick + (self.prefs.tab_completion_suffix if not self.input.text() else " "))
            self.input.setFocus()
        elif s.startswith("xmotd:"):
            buf = self.buffers.get(self.current) if self.current else None
            if buf is not None:
                block = unquote(s[6:])
                buf.motd_open ^= {block}          # open it, or fold it again
                sb = self.chat.verticalScrollBar()
                pos = sb.value()
                self._rerender_all(buf)
                sb.setValue(pos)
        elif s.startswith("xchan:"):
            chan = unquote(s[6:])
            if self.current:
                self.manager.execute(self.current[0], self.current[1], f"/join {chan}")
        elif url.scheme() in ("http", "https", "ftp"):
            QDesktopServices.openUrl(url)
        elif url.scheme() in ("irc", "ircs"):
            self.open_irc_url(url.toString())
        elif s.startswith("xpreview:"):
            buf = self.buffers.get(self.current) if self.current else None
            if buf is not None:
                self._request_preview(buf, unquote(s[9:]))
        elif s.startswith("xmsg:"):
            from PySide6.QtGui import QCursor
            self._message_menu(unquote(s[5:]), QCursor.pos())

    # ========================================================= navigation
    def _remember_folding(self) -> None:
        known = {n.id for n in self.manager.config.networks}
        self.prefs.folded_networks = sorted(n for n in self.tree.folded if n in known)
        self.manager.save_config()

    def _cycle(self, step: int) -> None:
        order = [k for k in self.tree.ordered(visible_only=True) if k in self.buffers]
        if self.current in self.buffers and self.current not in order:
            order = [k for k in self.tree.ordered() if k in self.buffers and (k in order or k == self.current)]
        if not order:
            return
        i = order.index(self.current) if self.current in order else 0
        self.select_buffer(*order[(i + step) % len(order)])

    def _select_index(self, n: int) -> None:
        order = [k for k in self.tree.ordered(visible_only=True) if k in self.buffers]
        if 0 <= n < len(order):
            self.select_buffer(*order[n])

    def _next_unread(self) -> None:
        order = [k for k in self.tree.ordered() if k in self.buffers]
        best = sorted((k for k in order if self.buffers[k].activity >= ACTIVITY_MESSAGE),
                      key=lambda k: -self.buffers[k].activity)
        if best:
            self.select_buffer(*best[0])

    def _close_current(self) -> None:
        if self.current:
            self.close_buffer(*self.current)

    def _clear_current(self) -> None:
        if self.current:
            buf = self.buffers[self.current]
            buf.records.clear()
            buf.clear()

    def show_search(self) -> None:
        self.search_bar.show()
        self.search_edit.setFocus()
        self.search_edit.selectAll()

    def _find(self, backwards: bool) -> None:
        text = self.search_edit.text()
        if not text:
            return
        flags = QTextDocument.FindFlag(0)
        if backwards:
            flags |= QTextDocument.FindBackward
        if self.search_case.isChecked():
            flags |= QTextDocument.FindCaseSensitively
        found = self.chat.find(text, flags)
        if not found:
            cur = self.chat.textCursor()
            cur.movePosition(cur.MoveOperation.End if backwards else cur.MoveOperation.Start)
            self.chat.setTextCursor(cur)
            found = self.chat.find(text, flags)
        self.search_status.setText("" if found else _("Sin resultados"))

    # ============================================================ menus
    def _channel_prefs(self, buf: Buffer, create: bool = True) -> ChannelPrefs | None:
        net = self.manager.config.network(buf.network_id)
        if net is None or buf.kind == BufferKind.SERVER:
            return None
        cp = net.channel_prefs.get(buf.key)
        if cp is None and create:
            cp = net.channel_prefs[buf.key] = ChannelPrefs()
        return cp

    def _is_favorite(self, buf: Buffer) -> bool:
        cp = self._channel_prefs(buf, create=False)
        return bool(cp and cp.favorite)

    def _tree_menu(self, nid: str, key: str, pos) -> None:
        menu = QMenu(self)
        net = self.manager.config.network(nid)
        state = self.net_state.get(nid, {}).get("state", ConnState.DISCONNECTED)
        if key == SERVER:
            if state == ConnState.DISCONNECTED:
                menu.addAction(_("Conectar"), lambda: self.connect_network(nid))
            else:
                menu.addAction(_("Reconectar"), lambda: self.manager.reconnect(nid))
                menu.addAction(_("Desconectar"), lambda: self.manager.disconnect(nid))
            menu.addAction(_("Lista de canales…"), lambda: self._open_channel_list(nid, request=True))
            menu.addAction(_("Entrar en un canal…"), lambda: self._join_dialog(nid))
            menu.addAction(_("Editar red…"), lambda: self._edit_network(nid))
            menu.addSeparator()
            folded = nid in self.tree.folded
            menu.addAction(_("Desplegar") if folded else _("Plegar"), lambda: self.tree.set_folded(nid, not folded))
            menu.addAction(_("Plegar las demás redes"), lambda: (self.tree.set_all_folded(True),
                                                                self.tree.set_folded(nid, False)))
            menu.addSeparator()
            menu.addAction(_("Cerrar"), lambda: self.close_buffer(nid, SERVER))
        else:
            buf = self.buffers.get((nid, key))
            if buf is None:
                return
            if buf.is_channel:
                cp = self._channel_prefs(buf, create=False) or ChannelPrefs()
                a = menu.addAction(_("Favorito"))
                a.setCheckable(True)
                a.setChecked(cp.favorite)
                a.triggered.connect(lambda on: self._set_channel_pref(buf, "favorite", on))
                auto = bool(net and any(casefold(x.split()[0]) == key for x in net.autojoin if x.split()))
                a = menu.addAction(_("Entrar automáticamente"))
                a.setCheckable(True)
                a.setChecked(auto)
                a.triggered.connect(lambda on: self._set_autojoin(buf, on))
                a = menu.addAction(_("Silenciar notificaciones"))
                a.setCheckable(True)
                a.setChecked(cp.mute)
                a.triggered.connect(lambda on: self._set_channel_pref(buf, "mute", on))
                a = menu.addAction(_("Ocultar entradas/salidas"))
                a.setCheckable(True)
                a.setChecked(cp.hide_joinpart if cp.hide_joinpart is not None else self.prefs.hide_joinpart)
                a.triggered.connect(lambda on: self._set_channel_pref(buf, "hide_joinpart", on))
                menu.addSeparator()
                if buf.joined:
                    menu.addAction(_("Salir del canal"), lambda: self.manager.execute(nid, key, f"/part {buf.name}"))
                else:
                    menu.addAction(_("Volver a entrar"), lambda: self.manager.execute(nid, key, f"/join {buf.name}"))
            elif buf.kind == BufferKind.QUERY:
                menu.addAction(_("WHOIS"), lambda: self.manager.execute(nid, key, f"/whois {buf.name}"))
                menu.addAction(_("Enviar archivo (DCC)…"), lambda: self._dcc_send_dialog(nid, buf.name))
                menu.addAction(_("Chat directo (DCC)"), lambda: self.manager.dcc_call("offer_chat", nid, buf.name))
                a = menu.addAction(_("Silenciar notificaciones"))
                cp = self._channel_prefs(buf, create=False) or ChannelPrefs()
                a.setCheckable(True)
                a.setChecked(cp.mute)
                a.triggered.connect(lambda on: self._set_channel_pref(buf, "mute", on))
            if buf.is_channel:
                menu.addAction(_("Opciones del canal…"), lambda: (self.select_buffer(nid, key), self.show_channel_ops()))
                cp = self._channel_prefs(buf, create=False) or ChannelPrefs()
                a = menu.addAction(_("Protección anti-flood"))
                a.setCheckable(True)
                a.setChecked(cp.flood_protect)
                a.triggered.connect(lambda on: self._set_channel_pref(buf, "flood_protect", on))
            menu.addAction(_("Separar ventana"), lambda: (self.select_buffer(nid, key), self.detach_current()))
            menu.addAction(_("Buscar en el historial…"), lambda: self._search_in(nid, key))
            menu.addAction(_("Limpiar"), lambda: self._ev_UiAction(ev.UiAction(nid, "clear", key)))
            menu.addSeparator()
            menu.addAction(_("Cerrar"), lambda: self.close_buffer(nid, key))
        menu.exec(pos)

    def _search_in(self, nid: str, key: str) -> None:
        from .dialogs.search import SearchDialog
        SearchDialog(self, "", nid, key).show()

    def _set_channel_pref(self, buf: Buffer, attr: str, value: bool) -> None:
        cp = self._channel_prefs(buf)
        if cp is None:
            return
        setattr(cp, attr, value)
        self.manager.save_config()
        if attr == "hide_joinpart":
            self._rerender(buf)
        self.tree.refresh(buf, self._is_favorite(buf))
        parent = self.tree.items.get((buf.network_id, SERVER))
        if parent:
            self.tree.sort_children(parent)

    def _set_autojoin(self, buf: Buffer, on: bool) -> None:
        net = self.manager.config.network(buf.network_id)
        if not net:
            return
        net.autojoin = [x for x in net.autojoin if not x.split() or casefold(x.split()[0]) != buf.key]
        if on:
            net.autojoin.append(buf.name)
        self.manager.save_config()

    def _user_menu(self, nicks: list[str], pos) -> None:
        if not self.current:
            return
        nid, key = self.current
        buf = self.buffers.get(self.current)
        if not buf or not buf.is_channel:
            return
        run = lambda cmd: self.manager.execute(nid, key, cmd)
        joined = " ".join(nicks)
        menu = QMenu(self)
        first = nicks[0]
        menu.addAction(_('Abrir privado con {first}').format(first=first), lambda: self.manager.open_query(nid, first))
        menu.addAction(_("WHOIS"), lambda: [run(f"/whois {n}") for n in nicks])
        menu.addAction(_("Copiar nick"), lambda: QGuiApplication.clipboard().setText(joined))
        menu.addAction(_("Enviar archivo (DCC)…"), lambda: self._dcc_send_dialog(nid, first))
        menu.addAction(_("Chat directo (DCC)"), lambda: self.manager.dcc_call("offer_chat", nid, first))
        menu.addSeparator()
        op = menu.addMenu(_("Operador"))
        op.addAction(_("Dar op (+o)"), lambda: run(f"/op {joined}"))
        op.addAction(_("Quitar op (-o)"), lambda: run(f"/deop {joined}"))
        op.addAction(_("Dar half-op (+h)"), lambda: run(f"/hop {joined}"))
        op.addAction(_("Quitar half-op (-h)"), lambda: run(f"/dehop {joined}"))
        op.addAction(_("Dar voz (+v)"), lambda: run(f"/voice {joined}"))
        op.addAction(_("Quitar voz (-v)"), lambda: run(f"/devoice {joined}"))
        op.addSeparator()
        def confirm(what: str, fn):
            def go():
                if len(nicks) > 1 and self.prefs.confirm_mass_actions and QMessageBox.question(
                        self, APP_NAME, _('¿{what} a {n_nicks} usuarios ({x}{x2})?').format(what=what, n_nicks=len(nicks), x=', '.join(nicks[:6]), x2='…' if len(nicks) > 6 else '')) \
                        != QMessageBox.Yes:
                    return
                fn()
            return go
        kick = op.addMenu(_("Expulsar"))
        kick.addAction(_("Sin motivo"), confirm(_("Expulsar"), lambda: [run('/kick {n}'.format(n=n)) for n in nicks]))
        for reason in self.prefs.kick_reasons:
            kick.addAction(reason, confirm(_("Expulsar"), lambda r=reason: [run('/kick {n} {r}'.format(n=n, r=r)) for n in nicks]))
        kick.addAction(_("Otro motivo…"), lambda: self._kick_custom(nicks))
        op.addAction(_("Banear"), confirm(_("Banear"), lambda: run('/ban {joined}'.format(joined=joined))))
        kb = op.addMenu(_("Banear y expulsar"))
        kb.addAction(_("Sin motivo"), confirm(_("Banear y expulsar"), lambda: [run(f"/kickban {n}") for n in nicks]))
        for reason in self.prefs.kick_reasons:
            kb.addAction(reason, confirm(_("Banear y expulsar"), lambda r=reason: [run(f"/kickban {n} {r}") for n in nicks]))
        op.addSeparator()
        op.addAction(_("Opciones del canal…"), self.show_channel_ops)
        ctcp = menu.addMenu(_("CTCP"))
        ctcp.addAction(_("VERSION"), lambda: [run(f"/version {n}") for n in nicks])
        ctcp.addAction(_("PING"), lambda: [run(f"/ping {n}") for n in nicks])
        ctcp.addAction(_("TIME"), lambda: [run(f"/ctcp {n} TIME") for n in nicks])
        menu.addSeparator()
        menu.addAction(_("Ignorar"), lambda: [run(f"/ignore {n}") for n in nicks])
        menu.addAction(_("Dejar de ignorar"), lambda: [run(f"/unignore {n}") for n in nicks])
        menu.exec(pos)

    def _kick_custom(self, nicks: list[str]) -> None:
        reason, ok = QInputDialog.getText(self, APP_NAME, _("Motivo de la expulsión:"))
        if ok and self.current:
            for n in nicks:
                self.manager.execute(self.current[0], self.current[1], f"/kick {n} {reason}".strip())

    def _fill_theme_menu(self) -> None:
        from .theme import all_themes, theme_label
        self.theme_menu.clear()
        grp = QActionGroup(self.theme_menu)
        for key, c in all_themes().items():
            act = self.theme_menu.addAction(theme_label(c))
            act.setCheckable(True)
            act.setChecked(self.prefs.theme == key)
            act.triggered.connect(lambda _u=False, k=key: self._set_theme(k))
            grp.addAction(act)
        self.theme_menu.addSeparator()
        a = self.theme_menu.addAction(_("Editor de temas…"))
        a.triggered.connect(self.show_themes)

    def show_xbnc_accounts(self) -> None:
        from .dialogs.xbnc_accounts import XbncAccountsDialog
        XbncAccountsDialog(self).exec()

    def show_mentions(self) -> None:
        """Everything that mentioned you, in every network, newest first (from the saved history)."""
        from .dialogs.search import SearchDialog
        d = SearchDialog(self)
        d.setWindowTitle(_("Menciones — xIRC"))
        d.mentions.setChecked(True)
        d.run()
        d.show()
        self._mentions_dialog = d

    def show_report_problem(self) -> None:
        from .dialogs.report_problem import ReportProblemDialog
        ReportProblemDialog(self).exec()

    def show_import_other(self) -> None:
        from .dialogs.import_other import ImportOtherDialog
        d = ImportOtherDialog(self)
        if d.exec():
            self.status_text.setText((_("Importada {n} red") if len(d.added) == 1 else
                                      _("Importadas {n} redes")).format(n=len(d.added)))
            if d.added:
                self.show_network_list()

    def show_wizard(self, start: str = "") -> None:
        """The connection assistant; start = "irc" or "xbnc" opens it on that choice."""
        from .dialogs.wizard import FirstRunWizard
        w = FirstRunWizard(self, start)
        ok = w.exec()
        if not self.manager.config.first_run_done:
            self.manager.config.first_run_done = True
            self.manager.save_config()
        if ok:
            for n in w.result_networks:
                self.connect_network(n.id)
        self._refresh_home()

    # ------------------------------------------------------------ start page and hints
    def show_home(self) -> None:
        """Show the start page in the middle (also when the last conversation is closed)."""
        if self.current:
            buf = self.buffers.get(self.current)
            if buf is not None:
                buf.marker_pending = True
        self.current = None
        self.tree.blockSignals(True)
        self.tree.setCurrentItem(None)
        self.tree.clearSelection()
        self.tree.blockSignals(False)
        self.chat.setDocument(QTextDocument(self))
        self.center_stack.setCurrentWidget(self.home)
        self.home.card_network.setFocus()            # the first thing to do, ready for Enter or Space
        self.status_text.setText(_("Inicio"))
        self._show_users(None)
        self._update_header()

    def _refresh_home(self) -> None:
        if self.center_stack.currentWidget() is not self.home:
            return
        nets = [(n.id, n.name, n.kind) for n in self.manager.config.networks]
        states = {nid: st.get("state", ConnState.DISCONNECTED) for nid, st in self.net_state.items()}
        nick = next((st.get("nick") for st in self.net_state.values() if st.get("nick")), "") or \
            (self.manager.config.networks[0].nick if self.manager.config.networks else "")
        self.home.refresh(nets, states, nick if self.manager.config.networks else "",
                          any(s == ConnState.CONNECTED for s in states.values()))

    def _open_network(self, nid: str) -> None:
        if (nid, SERVER) in self.buffers:
            self.select_buffer(nid, SERVER)
        else:
            self.connect_network(nid)

    def _update_hint(self) -> None:
        """A line above the writing field when a network window has nothing else to do in it."""
        buf = self.buffers.get(self.current) if self.current else None
        if buf is None or buf.kind != BufferKind.SERVER:
            self.hint_bar.hide()
            return
        nid = self.current[0]
        state = self.net_state.get(nid, {}).get("state", ConnState.DISCONNECTED)
        name = self.manager.network_name(nid)
        in_channel = any(k[0] == nid and b.kind == BufferKind.CHANNEL and b.joined for k, b in self.buffers.items())
        if state == ConnState.CONNECTED and not in_channel:
            self.hint_bar.show_hint(_("Ya estás conectado a {name}. Entra en un canal para empezar a hablar.")
                                    .format(name=name), _("Entrar en un canal"), lambda: self._join_dialog(nid),
                                    _("Ver la lista de canales"), lambda: self._open_channel_list(nid, request=True))
        elif state == ConnState.DISCONNECTED and self.manager.config.network(nid) is not None:
            self.hint_bar.show_hint(_("No estás conectado a {name}.").format(name=name), _("Conectar"),
                                    lambda: self.connect_network(nid), _("Editar la red"),
                                    lambda: self._edit_network(nid))
        else:
            self.hint_bar.hide()

    def _open_query_from_list(self, nick: str) -> None:
        if self.current:
            self.manager.open_query(self.current[0], nick)

    def _fill_favorites(self) -> None:
        self.fav_menu.clear()
        any_fav = False
        for net in self.manager.config.networks:
            for key, cp in net.channel_prefs.items():
                if cp.favorite:
                    any_fav = True
                    buf = self.buffers.get((net.id, key))
                    name = buf.name if buf else key
                    self.fav_menu.addAction(f"{name}  ({net.name})",
                                            lambda n=net.id, c=name: self._goto_or_join(n, c))
        if not any_fav:
            a = self.fav_menu.addAction(_("Sin favoritos (márcalos desde el menú del canal)"))
            a.setEnabled(False)

    def _goto_or_join(self, nid: str, chan: str) -> None:
        key = casefold(chan)
        if (nid, key) in self.buffers and self.buffers[(nid, key)].joined:
            self.select_buffer(nid, key)
        elif self.net_state.get(nid, {}).get("state") == ConnState.CONNECTED:
            self.manager.execute(nid, SERVER, f"/join {chan}")
        else:
            self.status_text.setText(_('Conéctate a {x} para entrar en {chan}').format(x=self.manager.network_name(nid), chan=chan))

    # ============================================================ tools
    def is_connected(self, nid: str) -> bool:
        return self.net_state.get(nid, {}).get("state") == ConnState.CONNECTED

    def _known_words(self) -> set[str]:
        words = set()
        buf = self.buffers.get(self.current) if self.current else None
        if buf:
            words.update(u.nick.lower() for u in buf.users)
            if buf.kind == BufferKind.QUERY:
                words.add(buf.name.lower())
            nick = self.net_state.get(buf.network_id, {}).get("nick")
            if nick:
                words.add(nick.lower())
        return words

    def _setup_spell(self) -> None:
        from ..spell import SpellChecker
        p = self.prefs
        if not p.spell_check or not SpellChecker.available():
            self.input.set_spell(None, False)
            return
        langs = tuple(p.spell_languages)
        if self.spell is None or langs != self._spell_langs:
            self._spell_langs = langs
            self.spell = SpellChecker(list(langs), self.paths.data / "diccionario_personal.txt")
            self.spell.load_async(self.spell_ready.emit)
        self.input.set_spell(self.spell, True)

    def _grab_urls(self, e: ev.ChatLine, buf: Buffer) -> None:
        from .render import URL_RE, _trim_url
        for m in URL_RE.finditer(formatting.strip(e.text)):
            url, _u = _trim_url(m.group(1))
            self.urls.append((e.time, self.manager.network_name(e.network_id), buf.name, e.nick, url))
        if len(self.urls) > self.prefs.url_grabber_max:
            del self.urls[:len(self.urls) - self.prefs.url_grabber_max]
        w = self._tool_windows.get("urls")
        if w is not None and w.isVisible():
            w.refresh()

    def show_tool(self, name: str) -> QWidget:
        from .dialogs.tools import DccWindow, NotifyWindow, PluginsWindow, UrlGrabberWindow
        w = self._tool_windows.get(name)
        if w is None:
            cls = {"dcc": DccWindow, "urls": UrlGrabberWindow, "notify": NotifyWindow, "plugins": PluginsWindow}[name]
            w = cls(self)
            self._tool_windows[name] = w
            if name == "dcc":
                for info in self.dcc_infos.values():
                    w.update_info(info)
        elif hasattr(w, "refresh"):
            w.refresh()
        if name == "notify":
            w.fill_networks()
        w.show()
        w.raise_()
        return w

    def _ev_DccChanged(self, e) -> None:
        new = e.info.id not in self.dcc_infos
        self.dcc_infos[e.info.id] = e.info
        w = self._tool_windows.get("dcc")
        if new and e.info.state == "offered":
            w = self.show_tool("dcc")
            if self.tray and self.tray.isVisible() and not self.isActiveWindow():
                what = _("un chat directo") if e.info.kind == "chat" else _('el archivo {filename}').format(filename=e.info.filename)
                self.tray.showMessage(APP_NAME, _('{nick} te ofrece {what}').format(nick=e.info.nick, what=what), self.icon, 6000)
            QApplication.alert(self, 0)
        if w is not None:
            w.update_info(e.info)

    def _dcc_send_dialog(self, nid: str, nick: str) -> None:
        path, _u = QFileDialog.getOpenFileName(self, _('Enviar archivo a {nick}').format(nick=nick))
        if path:
            self.manager.dcc_call("send_file", nid, nick, path)
            self.show_tool("dcc")

    def _files_dropped(self, paths: list) -> None:
        buf = self.buffers.get(self.current) if self.current else None
        if not buf or buf.kind != BufferKind.QUERY:
            self.status_text.setText(_("Suelta archivos en una conversación privada para enviarlos por DCC"))
            return
        names = "\n".join(Path(p).name for p in paths)
        if QMessageBox.question(self, APP_NAME, _('¿Enviar a {name} por DCC?\n\n{names}').format(name=buf.name, names=names)) == QMessageBox.Yes:
            for p in paths:
                self.manager.dcc_call("send_file", buf.network_id, buf.name, p)
            self.show_tool("dcc")

    # ============================================================ dialogs
    def show_network_list(self) -> None:
        NetworkListDialog(self).exec()

    def show_preferences(self) -> None:
        PreferencesDialog(self).exec()

    def show_channel_list(self) -> None:
        if not self.current:
            self.status_text.setText(_("Selecciona una red conectada"))
            return
        self._open_channel_list(self.current[0], request=True)

    def _open_channel_list(self, nid: str, request: bool) -> ChannelListDialog:
        dlg = self.channel_list_dialogs.get(nid)
        if dlg is None:
            dlg = ChannelListDialog(self, nid)
            self.channel_list_dialogs[nid] = dlg
        dlg.show()
        dlg.raise_()
        if request:
            dlg.refresh()
        return dlg

    def _edit_network(self, nid: str) -> None:
        from .dialogs.network_edit import NetworkEditDialog
        net = self.manager.config.network(nid)
        if net and NetworkEditDialog(net, self.manager.secrets, self, self.manager.config.identities, self.manager.known_hosts).exec():
            self.manager.update_network(net)
            self.manager.save_config()
            self.network_renamed(nid)

    def _join_dialog(self, nid: str = "") -> None:
        """Ask which channel to join: on NID, the current network, or the first connected one."""
        from .dialogs.join import JoinChannelDialog
        nid = nid or (self.current[0] if self.current else "")
        if not nid or not self.is_connected(nid):
            nid = next((n for n, st in self.net_state.items() if st.get("state") == ConnState.CONNECTED), nid)
        if not nid or not self.is_connected(nid):
            QMessageBox.information(self, APP_NAME, _("Para entrar en un canal, primero conéctate a una red."))
            return
        JoinChannelDialog(self, nid).exec()

    def _toggle_away(self) -> None:
        if not self.current:
            return
        away = self.net_state.get(self.current[0], {}).get("away")
        self.manager.execute(self.current[0], self.current[1], "/back" if away else "/away")

    def _about(self) -> None:
        QMessageBox.about(self, _('Acerca de {APP_NAME}').format(APP_NAME=APP_NAME), about_html())

    def _import_config(self) -> None:
        path, _u = QFileDialog.getOpenFileName(self, _("Importar configuración"), "", "JSON (*.json)")
        if not path:
            return
        try:
            new = ConfigStore.import_from(Path(path))
        except Exception as exc:
            QMessageBox.warning(self, APP_NAME, _('No se pudo importar: {exc}').format(exc=exc))
            return
        if QMessageBox.question(self, APP_NAME, _('Se importarán {n_networks} redes, preferencias, alias e ignorados. Las redes con el mismo identificador se sustituirán. ¿Continuar?').format(n_networks=len(new.networks))) \
                != QMessageBox.Yes:
            return
        cfg = self.manager.config
        existing = {n.id: i for i, n in enumerate(cfg.networks)}
        for n in new.networks:
            if n.id in existing:
                cfg.networks[existing[n.id]] = n
            else:
                cfg.networks.append(n)
        for k, v in vars(new.preferences).items():
            setattr(cfg.preferences, k, v)
        cfg.aliases.clear()
        cfg.aliases.update(new.aliases)
        cfg.ignores[:] = new.ignores
        self.manager.save_config()
        self.apply_preferences()
        QMessageBox.information(self, APP_NAME, _("Configuración importada. Las contraseñas no se incluyen en "
                                "los archivos exportados: vuelve a introducirlas si hace falta."))

    def _export_config(self) -> None:
        path, _u = QFileDialog.getSaveFileName(self, _("Exportar configuración"), "xirc-config.json", "JSON (*.json)")
        if path:
            try:
                ConfigStore.export_to(self.manager.config, Path(path))
                self.status_text.setText(_('Configuración exportada a {path} (sin contraseñas)').format(path=path))
            except OSError as exc:
                QMessageBox.warning(self, APP_NAME, _('No se pudo exportar: {exc}').format(exc=exc))

    # ======================================================== networks
    def open_irc_url(self, url: str) -> None:
        """Open irc:// or ircs:// links: reuse a matching network or create one."""
        from ..config.settings import NetworkConfig, ServerEntry
        from ..core.ircurl import parse_irc_url
        try:
            u = parse_irc_url(url)
        except ValueError as exc:
            QMessageBox.warning(self, APP_NAME, _('Enlace IRC no válido: {exc}').format(exc=exc))
            return
        net = next((n for n in self.manager.config.networks
                    if any(s.host.lower() == u.host for s in n.servers)), None)
        if net is None:
            # a link can point anywhere: a server you have not saved sees your IP address and nick, so ask first
            if QMessageBox.question(self, APP_NAME, _("¿Conectar a {host}? No es ninguna de tus redes: ese servidor "
                                                     "verá tu dirección IP y tu nick.").format(host=u.host)) \
                    != QMessageBox.Yes:
                return
            base = self.manager.config.networks[0] if self.manager.config.networks else None
            net = NetworkConfig(name=u.host, servers=[ServerEntry(u.host, u.port, u.tls)],
                                nick=base.nick if base else "xirc_user")
            self.manager.config.networks.append(net)
            self.manager.save_config()
        joins = [f"/join {c}" + (f" {u.key}" if u.key else "") for c in u.channels]
        state = self.net_state.get(net.id, {}).get("state", ConnState.DISCONNECTED)
        if state == ConnState.CONNECTED:
            for j in joins:
                self.manager.execute(net.id, SERVER, j)
        else:
            self._pending_joins.setdefault(net.id, []).extend(joins)
            self.connect_network(net.id)

    def connect_network(self, nid: str) -> None:
        self._ensure_buffer(nid, SERVER)
        self.select_buffer(nid, SERVER)
        self.manager.connect(nid)

    def network_renamed(self, nid: str) -> None:
        name = self.manager.network_name(nid)
        st = self.net_state.get(nid, {}).get("state", ConnState.DISCONNECTED)
        if (nid, SERVER) in self.tree.items:
            self.tree.set_network_state(nid, name, st, "")
        buf = self.buffers.get((nid, SERVER))
        if buf:
            buf.name = name
        self._update_header()

    def network_removed(self, nid: str) -> None:
        for k in [k for k in list(self.buffers) if k[0] == nid and k[1] != SERVER]:
            self._remove_buffer(*k)
        self._remove_buffer(nid, SERVER)

    # ========================================================= lifecycle
    def _toggle_visible(self) -> None:
        if self.isVisible() and not self.isMinimized():
            self.hide()
        else:
            self.showNormal()
            self.raise_()
            self.activateWindow()

    def _restore_window(self) -> None:
        w = self.manager.config.window
        if w.geometry:
            self.restoreGeometry(QByteArray.fromBase64(w.geometry.encode()))
        if w.splitter:
            self.splitter.restoreState(QByteArray.fromBase64(w.splitter.encode()))

    def _save_window(self) -> None:
        w = self.manager.config.window
        w.geometry = bytes(self.saveGeometry().toBase64()).decode()
        w.splitter = bytes(self.splitter.saveState().toBase64()).decode()

    def closeEvent(self, event) -> None:
        if self.prefs.minimize_to_tray and self.tray and self.tray.isVisible() and not getattr(self, "_quitting", False):
            self.hide()
            event.ignore()
            return
        self._quitting = True
        self._save_window()
        self.manager.save_config()
        self.previews.shutdown()             # pending downloads must not hold the exit
        self.avatar_fetcher.shutdown()
        event.accept()
        QTimer.singleShot(0, self.app.quit)

    def quit_app(self) -> None:
        self._quitting = True
        self.close()

    def changeEvent(self, e) -> None:
        super().changeEvent(e)
        if e.type() == e.Type.ActivationChange and self.isActiveWindow() and self.current:
            self._mark_current_read()
            buf = self.buffers.get(self.current)
            if buf and buf.activity:
                buf.activity = ACTIVITY_NONE
                buf.unread = 0
                self.tree.refresh(buf, self._is_favorite(buf))
